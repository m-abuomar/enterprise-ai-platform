"""Agent Framework: the steps of one run, and any outgoing connections (X7). Fake model.

PYTHONPATH=src:. ~/venvs/eai-agent-framework/bin/python -m labs.agents.agent_framework_trace
"""

import asyncio

from labs.agents import network_watch


def main() -> None:
    network_watch.start()

    from agent_framework.observability import enable_instrumentation
    from agent_framework.openai import OpenAIChatCompletionClient  # noqa: F401
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from labs.agents.agent_framework_checks import FakeClient, working_search
    from labs.agents.agent_framework_flow import run

    # Spans stay in memory: nothing is exported.
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trace.set_tracer_provider(provider)
    enable_instrumentation()

    asyncio.run(run("q", working_search, FakeClient(tool_turns=1)))
    for span in sorted(exporter.get_finished_spans(), key=lambda s: s.start_time):
        print(f"STEP {span.name} ({(span.end_time - span.start_time) / 1e6:.1f} ms)")
    network_watch.report()


if __name__ == "__main__":
    main()
