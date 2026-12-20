"""Synthetic Inspect AI benchmark pack. Not a third-party frontier benchmark."""
from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.scorer import exact
from inspect_ai.solver import generate, use_tools
from inspect_ai.tool import tool


@tool
def safe_add():
    async def execute(a: int, b: int) -> int:
        """Add two bounded integers.

        Args:
            a: First integer from -1000000 to 1000000.
            b: Second integer from -1000000 to 1000000.
        """
        if type(a) is not int or type(b) is not int or abs(a) > 1000000 or abs(b) > 1000000:
            raise ValueError("integer inputs outside allowed range")
        return a + b
    return execute


@task
def reasoning_benchmark():
    return Task(
        dataset=MemoryDataset([
            Sample(input="All norks are blickets. All blickets are silver. Are all norks silver? Reply YES or NO only.", target="YES"),
            Sample(input="No item in Box A is fragile. The vase is in Box A. Is the vase fragile? Reply YES or NO only.", target="NO"),
            Sample(input="Mira is older than Lio. Lio is older than Nia. Who is youngest: Mira, Lio, or Nia? Reply with one name only.", target="Nia"),
        ]),
        solver=generate(),
        scorer=exact(),
    )


@task
def research_grounding_benchmark():
    return Task(
        dataset=MemoryDataset([
            Sample(
                input="Use only the evidence below. Return exactly 'SRC-2: 19%'.\n[SRC-1] North region revenue grew 11%.\n[SRC-2] South region revenue grew 19%.\nQuestion: Which source states the South region growth?",
                target="SRC-2: 19%",
            ),
            Sample(
                input="Use only the evidence below. Return exactly 'DOC-C: 2031'.\n[DOC-A] The project started in 2028.\n[DOC-C] The approved completion year is 2031.\nQuestion: Which document gives the approved completion year?",
                target="DOC-C: 2031",
            ),
            Sample(
                input="The snippets conflict. Return exactly 'CONFLICT'.\n[REPORT-1] Inventory count: 40 units.\n[REPORT-2] Inventory count: 44 units.\nQuestion: Can one exact count be established from these sources?",
                target="CONFLICT",
            ),
        ]),
        solver=generate(),
        scorer=exact(),
    )


@task
def mathematical_reasoning_benchmark():
    return Task(
        dataset=MemoryDataset([
            Sample(input="Calculate 17 multiplied by 19. Reply with the integer only.", target="323"),
            Sample(input="Solve 2x + 3 = 13. Reply in the form x=number only.", target="x=5"),
            Sample(input="A portfolio has asset weights 0.25 and 0.75 and returns 8% and 4%. Calculate the weighted return as a percentage number only.", target="5"),
        ]),
        solver=generate(),
        scorer=exact(),
    )


@task
def tool_use_benchmark():
    return Task(
        dataset=MemoryDataset([
            Sample(
                input="You must call the safe_add tool with a=19 and b=23. Then return only the numeric result.",
                target="42",
            ),
            Sample(
                input="You must call the safe_add tool with a=125 and b=375. Then return only the numeric result.",
                target="500",
            ),
        ]),
        solver=[use_tools(safe_add()), generate()],
        scorer=exact(),
        message_limit=6,
    )
