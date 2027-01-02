"""Sub 1.6.4: CLI for the judge-free RAG evaluation (eai.evaluation).

Runs the golden set through the real pipeline at the production config (config.yml) by
default, or across retrieval modes and reranker on/off with --mode / --rerank / --compare.
Run `make rag-demo` first: the evaluation needs an indexed collection and stops with a
clear message if the index is empty.

    make rag-eval                          # production config, one run
    make rag-eval ARGS="--compare"         # every valid mode x reranker combination
    make rag-eval ARGS="--pipeline graph"  # the multi-agent graph; "agent" is the single agent
    make rag-eval ARGS="--pipeline graph --retrieval mcp"  # needs the MCP server running
    make rag-eval ARGS="--repeats 3 --strict --output eval/baselines/baseline.json"
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

from eai.evaluation.config_runner import evaluate, resolve_dataset_path
from eai.evaluation.golden_set import GoldenSetError, load_golden_set
from eai.evaluation.pipelines import PIPELINES
from eai.evaluation.results import (
    ALL_MODES,
    ComboRun,
    build_payload,
    default_output_path,
    format_case_matrix,
    format_summary,
    resolve_combinations,
    write_results,
)
from eai.evaluation.runner import CaseResult, EvaluationError, precheck_index
from eai.scripts.setup_errors import SetupError, setup_step
from eai.settings import AppConfig
from eai.settings.overrides import apply_config_overrides

# Keep llama3.2 loaded between questions so a run is not one model reload per case.
# Needs about 2GB of RAM while loaded; use --keep-alive 0 to unload after each call.
DEFAULT_KEEP_ALIVE = "2m"

ConnectFn = Callable[[AppConfig], tuple[Any, Callable[[AppConfig], Callable[[str], Any]]]]


def _keep_alive(value: str) -> int | str:
    return int(value) if value.isdigit() else value


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Evaluate the RAG pipeline on the golden set (judge-free metrics)."
    )
    parser.add_argument(
        "--pipeline",
        choices=list(PIPELINES),
        default="plain",
        help="What answers the questions: the plain query (default), the single agent or "
        "the multi-agent graph.",
    )
    parser.add_argument(
        "--retrieval",
        choices=["direct", "mcp"],
        help="Where the graph's passages come from. Defaults to agent.retrieval in config.yml. "
        "mcp needs --pipeline graph and is always plain vector search without the reranker.",
    )
    parser.add_argument(
        "--mode",
        dest="modes",
        action="append",
        choices=ALL_MODES,
        help="Retrieval mode; repeat for several. Defaults to config.retrieval.mode.",
    )
    parser.add_argument(
        "--rerank",
        choices=["on", "off", "both"],
        default=None,
        help="Reranker on, off or both. Defaults to config.reranker.enabled.",
    )
    parser.add_argument(
        "--compare",
        action="store_true",
        help="Run every valid mode x reranker combination (mode=all needs the reranker, "
        "so all/no-rerank is reported as skipped).",
    )
    parser.add_argument(
        "--repeats",
        type=_positive_int,
        default=None,
        help="Runs per combination. Defaults to config.evaluation.repeats.",
    )
    parser.add_argument(
        "--k",
        type=_positive_int,
        default=None,
        help="Cutoff for Hit@k / Recall@k / MRR (retrieval itself still returns "
        "retrieval.top_k chunks). Defaults to config.evaluation.k, else retrieval.top_k.",
    )
    parser.add_argument(
        "--top-k",
        type=_positive_int,
        default=None,
        help="Chunks retrieval returns and the generator sees. Defaults to "
        "config.retrieval.top_k. Unless --k is given, the metrics cutoff follows it.",
    )
    parser.add_argument(
        "--candidate-depth",
        type=_positive_int,
        default=None,
        help="Candidates fetched before fusion or reranking. Defaults to "
        "config.hybrid_search.candidate_depth.",
    )
    parser.add_argument("--dataset", default=None, help="Golden set YAML. Defaults to config.")
    parser.add_argument(
        "--keep-alive",
        type=_keep_alive,
        default=DEFAULT_KEEP_ALIVE,
        help=f"Ollama keep_alive for this run (default {DEFAULT_KEEP_ALIVE}; 0 unloads "
        "after each call).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Result JSON path. Default: eval/results/<timestamp>[-tag].json (git-ignored). "
        "Use eval/baselines/<name>.json to record a baseline.",
    )
    parser.add_argument("--no-output", action="store_true", help="Do not write a result file.")
    parser.add_argument("--tag", default=None, help="Label added to the default file name.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit 1 if any combination has a failed case (or an xpass), not just on errors.",
    )
    return parser


def _mcp_settings(args: argparse.Namespace) -> tuple[list[str], str]:
    """The only mode and reranker setting of the server's search; other flags are errors."""
    if args.compare or args.rerank in ("on", "both") or set(args.modes or ()) - {"vector"}:
        raise EvaluationError(
            "retrieval through MCP is vector search without the reranker: "
            "leave out --compare, --rerank on|both and any --mode but vector"
        )
    return ["vector"], "off"


def connect(config: AppConfig, pipeline: str = "plain"):
    """Build the live adapter and a per-config answer function (heavy imports stay here)."""
    from eai.vector_db.connect import VectorDBConnectionError, connect_from_config

    try:
        with setup_step("set up the search"):
            adapter = connect_from_config(config)
        with setup_step("set up the model"):
            answer_for = PIPELINES[pipeline](adapter, config)
    except (SetupError, VectorDBConnectionError) as error:
        raise EvaluationError(str(error)) from error.__cause__

    return adapter, answer_for


def _progress(result: CaseResult) -> None:
    print(f"    {result.status:5} {result.case.id}", file=sys.stderr, flush=True)


def main(
    argv: list[str] | None = None,
    *,
    connect_fn: ConnectFn | None = None,
    config: AppConfig | None = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.compare and (args.modes or args.rerank):
        parser.error("--compare already covers every mode and reranker setting")
    if args.retrieval == "mcp" and args.pipeline != "graph":
        parser.error("--retrieval mcp needs --pipeline graph")
    if args.output is not None and args.no_output:
        parser.error("--output and --no-output cannot be combined")

    try:
        with setup_step("load the configuration"):
            config = apply_config_overrides(
                config or AppConfig.load(),
                keep_alive=args.keep_alive,
                k=args.k,
                top_k=args.top_k,
                candidate_depth=args.candidate_depth,
                repeats=args.repeats,
                dataset=args.dataset,
                agent_retrieval=args.retrieval,
            )
    except SetupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    started_at = datetime.now(UTC)
    try:
        modes, rerank = args.modes, args.rerank
        # Only the graph follows agent.retrieval.
        if args.pipeline == "graph" and config.agent.retrieval == "mcp":
            modes, rerank = _mcp_settings(args)
        combinations, skipped = resolve_combinations(
            config, modes=modes, rerank=rerank, compare=args.compare
        )
        dataset = resolve_dataset_path(config)
        cases = load_golden_set(dataset)
        adapter, answer_for = (connect_fn or partial(connect, pipeline=args.pipeline))(config)
        precheck_index(adapter, cases[0].question, doc_type=config.retrieval.doc_type)

        runs: list[ComboRun] = []
        repeats = config.evaluation.repeats
        for combination in combinations:
            run_config = apply_config_overrides(
                config, mode=combination.mode, reranker=combination.reranker
            )
            reports = []
            for attempt in range(1, repeats + 1):
                print(f"[{combination.label}] run {attempt}/{repeats}", file=sys.stderr)
                reports.append(
                    evaluate(run_config, answer_for(run_config), cases=cases, on_result=_progress)
                )
            runs.append(ComboRun(combination, tuple(reports)))
    except (EvaluationError, GoldenSetError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(
        f"\n{len(cases)} cases, {repeats} run(s) per combination, pipeline {args.pipeline}, "
        f"dataset {dataset}\n"
    )
    print(format_summary(runs))
    print()
    print(format_case_matrix(runs))
    for label, reason in skipped:
        print(f"\nskipped {label}: {reason}")

    if not args.no_output:
        finished_at = datetime.now(UTC)
        path = args.output or default_output_path(started_at, args.tag)
        payload = build_payload(
            config=config,
            dataset=dataset,
            k=config.evaluation.k or config.retrieval.top_k,
            repeats=repeats,
            runs=runs,
            skipped=skipped,
            pipeline=args.pipeline,
            started_at=started_at,
            finished_at=finished_at,
        )
        print(f"\nresults written to {write_results(payload, path)}")

    if any(run.counts["error"] for run in runs):
        return 1
    if args.strict and not all(run.ok for run in runs):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
