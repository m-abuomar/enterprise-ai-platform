"""X6: installed size, import time and peak memory of one framework (3.1.2).

PYTHONPATH=src:. ~/venvs/eai-langgraph/bin/python -m labs.agents.measure langgraph
PYTHONPATH=src:. ~/venvs/eai-agent-framework/bin/python -m labs.agents.measure agent_framework
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
from importlib.metadata import distributions

from eai.repo_paths import REPO_ROOT

RUNS = 5
# What the project already loads for retrieval, to see what a framework adds on top.
PROJECT = "import chromadb, sentence_transformers, eai.rag.query"
# The imports a Cloudflare deployment needs, then one run with the fake model.
FRAMEWORKS = {
    "langgraph": (
        "from langchain_cloudflare import ChatCloudflareWorkersAI; "
        "from labs.agents import langgraph_checks as c"
    ),
    "agent_framework": (
        "from agent_framework.openai import OpenAIChatCompletionClient; "
        "from labs.agents import agent_framework_checks as c"
    ),
}
CHILD = """
import contextlib, io, json, resource, sys, time
exec(sys.argv[1])
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
start = time.perf_counter()
exec(sys.argv[2])
seconds = time.perf_counter() - start
with contextlib.redirect_stdout(io.StringIO()):
    c.check("normal", c.working_search, 1)
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(json.dumps({"seconds": seconds, "peak": peak / 1024, "added": (peak - before) / 1024}))
"""


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def extra_packages() -> dict[str, int]:
    """Bytes of every installed package that the project's own pins do not include."""
    lines = (REPO_ROOT / "requirements.txt").read_text().splitlines()
    pinned = {canonical(line.split("==")[0]) for line in lines if "==" in line}
    pinned |= {"torch", "pip"}
    sizes = {}
    for dist in distributions():
        name = canonical(dist.metadata["Name"])
        if name not in pinned:
            paths = (dist.locate_file(file) for file in dist.files or [])
            sizes[name] = sum(path.stat().st_size for path in paths if path.is_file())
    return sizes


def measure(before: str, imports: str) -> dict[str, float]:
    """The median of RUNS fresh processes, after one unmeasured run to fill the caches."""
    command = [sys.executable, "-c", CHILD, before, imports]
    results = []
    for _ in range(RUNS + 1):
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode != 0:
            raise SystemExit(done.stderr)
        results.append(json.loads(done.stdout.splitlines()[-1]))
    return {key: statistics.median(r[key] for r in results[1:]) for key in results[0]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("framework", choices=FRAMEWORKS)
    framework = parser.parse_args().framework

    sizes = extra_packages()
    print(f"EXTRA PACKAGES: {len(sizes)}, {sum(sizes.values()) / 1024**2:.1f} MiB")
    for name, size in sorted(sizes.items(), key=lambda item: -item[1])[:8]:
        print(f"  {name}: {size / 1024**2:.1f} MiB")
    for label, before in (("ALONE", "pass"), ("ON TOP OF THE PROJECT", PROJECT)):
        result = measure(before, FRAMEWORKS[framework])
        print(
            f"{label}: import {result['seconds']:.2f} s, peak {result['peak']:.0f} MiB, "
            f"added {result['added']:.0f} MiB (median of {RUNS})"
        )


if __name__ == "__main__":
    main()
