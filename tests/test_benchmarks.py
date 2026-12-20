from evaluation.benchmarks import (
    reasoning_benchmark,
    research_grounding_benchmark,
    mathematical_reasoning_benchmark,
    tool_use_benchmark,
)


def test_four_benchmark_domains_are_registered():
    tasks = [
        reasoning_benchmark(),
        research_grounding_benchmark(),
        mathematical_reasoning_benchmark(),
        tool_use_benchmark(),
    ]
    assert [len(task.dataset) for task in tasks] == [3, 3, 3, 2]
