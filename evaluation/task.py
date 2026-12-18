"""Public synthetic integration check, NOT a frontier benchmark."""
from inspect_ai import Task, task
from inspect_ai.dataset import Sample, MemoryDataset
from inspect_ai.model import ModelOutput
from inspect_ai.scorer import exact
from inspect_ai.solver import solver
from musitu_infra.quant import solve_linear
import json

@solver
def numerical_solver():
    async def solve(state, generate):
        data=json.loads(state.input_text)
        answer=solve_linear(data["a"],data["b"])
        state.output=ModelOutput.from_content("musitu-numerical",json.dumps([round(float(x),6) for x in answer]))
        return state
    return solve

@task
def numerical_contract():
    return Task(dataset=MemoryDataset([
        Sample(input='{"a":[[2,0],[0,3]],"b":[4,9]}',target="[2.0, 3.0]"),
        Sample(input='{"a":[[1,1],[1,-1]],"b":[4,2]}',target="[3.0, 1.0]"),
    ]),solver=numerical_solver(),scorer=exact())
