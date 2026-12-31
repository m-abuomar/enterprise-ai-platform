import pytest

from eai.evaluation.golden_set import GoldenCase
from eai.evaluation.runner import EvaluationError, precheck_index, run_evaluation

GOOD = {"answer": "It is alpha.", "sources": ["a.md"], "contexts": ["alpha text"]}
BAD = {"answer": "No idea.", "sources": ["a.md"], "contexts": ["alpha text"]}


def make_case(case_id, *, known_failing=None):
    return GoldenCase(
        id=case_id,
        question=f"question {case_id}",
        expected_source="a.md",
        chunk_markers=("alpha",),
        expected_keyphrases=("alpha",),
        known_failing=known_failing,
    )


def make_answer_fn(by_case_id):
    def answer_fn(question):
        value = by_case_id[question.removeprefix("question ")]
        if isinstance(value, Exception):
            raise value
        return value

    return answer_fn


def test_statuses_cover_pass_fail_xfail_xpass():
    cases = [
        make_case("p"),
        make_case("f"),
        make_case("xf", known_failing="why"),
        make_case("xp", known_failing="why"),
    ]
    answers = {"p": GOOD, "f": BAD, "xf": BAD, "xp": GOOD}

    report = run_evaluation(cases, make_answer_fn(answers))

    assert [r.status for r in report.results] == ["pass", "fail", "xfail", "xpass"]
    assert report.counts == {"pass": 1, "fail": 1, "xfail": 1, "xpass": 1, "error": 0}
    assert not report.ok


def test_ok_when_only_passes_and_expected_failures():
    cases = [make_case("p"), make_case("xf", known_failing="why")]

    report = run_evaluation(cases, make_answer_fn({"p": GOOD, "xf": BAD}))

    assert report.ok


def test_summary_excludes_known_failing_and_errors():
    cases = [
        make_case("p"),
        make_case("f"),
        make_case("xf", known_failing="why"),
        make_case("e"),
    ]
    answers = {"p": GOOD, "f": BAD, "xf": BAD, "e": RuntimeError("boom")}

    report = run_evaluation(cases, make_answer_fn(answers))

    assert report.summary["cases"] == 2.0
    assert report.summary["keyphrase_pass_rate"] == 0.5
    assert report.summary["hit_rate"] == 1.0


def test_summary_is_none_when_nothing_was_scored():
    report = run_evaluation([make_case("e")], make_answer_fn({"e": RuntimeError("boom")}))

    assert report.summary is None


def test_pipeline_exception_is_an_error_not_a_score_and_the_run_continues():
    cases = [make_case("e"), make_case("p")]

    report = run_evaluation(cases, make_answer_fn({"e": RuntimeError("ollama down"), "p": GOOD}))

    errored, passed = report.results
    assert errored.status == "error"
    assert errored.metrics is None
    assert errored.error == "RuntimeError: ollama down"
    assert passed.status == "pass"
    assert report.counts["error"] == 1
    assert not report.ok


def test_empty_retrieval_aborts_with_an_actionable_message():
    empty = {"answer": "The context does not contain it.", "sources": [], "contexts": []}

    with pytest.raises(EvaluationError, match="make rag-demo"):
        run_evaluation([make_case("c")], make_answer_fn({"c": empty}))


def test_result_without_contexts_aborts():
    no_contexts = {"answer": "x", "sources": ["a.md"]}

    with pytest.raises(EvaluationError, match="contexts"):
        run_evaluation([make_case("c")], make_answer_fn({"c": no_contexts}))


def test_no_cases_raises():
    with pytest.raises(EvaluationError, match="no cases"):
        run_evaluation([], make_answer_fn({}))


def test_on_result_is_called_per_case_in_order():
    seen = []

    run_evaluation(
        [make_case("a"), make_case("b")],
        make_answer_fn({"a": GOOD, "b": BAD}),
        on_result=lambda result: seen.append(result.case.id),
    )

    assert seen == ["a", "b"]


def test_k_limits_the_retrieval_metrics():
    ranked = {
        "answer": "It is alpha.",
        "sources": ["b.md", "a.md"],
        "contexts": ["unrelated", "alpha text"],
    }
    case = make_case("c")

    full = run_evaluation([case], make_answer_fn({"c": ranked})).results[0].metrics
    top1 = run_evaluation([case], make_answer_fn({"c": ranked}), k=1).results[0].metrics

    assert full.hit == 1.0
    assert full.reciprocal_rank == 0.5
    assert top1.hit == 0.0


def test_results_keep_sources_and_contexts_as_tuples():
    result = run_evaluation([make_case("c")], make_answer_fn({"c": GOOD})).results[0]

    assert result.sources == ("a.md",)
    assert result.contexts == ("alpha text",)
    assert result.answer == "It is alpha."


class FakeAdapter:
    def __init__(self, documents=None, error=None):
        self.documents = documents if documents is not None else []
        self.error = error
        self.calls = []

    def query(self, question, k=5, doc_type="primary"):
        self.calls.append((question, k, doc_type))
        if self.error is not None:
            raise self.error
        return {"documents": [self.documents], "metadatas": [[{} for _ in self.documents]]}


def test_precheck_passes_when_a_chunk_comes_back_and_probes_with_k1_and_doc_type():
    adapter = FakeAdapter(documents=["some chunk"])

    precheck_index(adapter, "a question", doc_type="primary")

    assert adapter.calls == [("a question", 1, "primary")]


def test_precheck_fails_on_an_empty_index_and_names_the_fix():
    with pytest.raises(EvaluationError, match="make rag-demo") as excinfo:
        precheck_index(FakeAdapter(documents=[]), "a question", doc_type="primary")

    assert "primary" in str(excinfo.value)


def test_precheck_reports_adapters_without_doc_type_filtering():
    adapter = FakeAdapter(error=NotImplementedError())

    with pytest.raises(EvaluationError, match="doc_type filtering"):
        precheck_index(adapter, "a question", doc_type="primary")
