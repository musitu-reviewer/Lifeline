"""Small real local-model smoke evaluation; not a frontier benchmark."""
from inspect_ai import Task, task
from inspect_ai.dataset import Sample, MemoryDataset
from inspect_ai.model import ModelOutput
from inspect_ai.scorer import exact
from inspect_ai.solver import solver
from musitu_infra.gateway import Gateway
import asyncio

@solver
def actual_gateway():
    gateway=Gateway({"local":{"model":"openai/qwen2.5:0.5b-instruct","api_key":"local-ollama-no-secret","api_base":"http://127.0.0.1:11434/v1"}},timeout=90,max_tokens=32)
    async def solve(state, generate):
        answer=await asyncio.to_thread(gateway.complete,"local",[{"role":"user","content":state.input_text}])
        state.output=ModelOutput.from_content("ollama/qwen2.5:0.5b-instruct",answer.strip())
        return state
    return solve

@task
def provider_smoke():
    return Task(dataset=MemoryDataset([
        Sample(input="What is 2 + 3? Reply with only the numeral.",target="5"),
        Sample(input="What is the capital of France? Reply with only the city name.",target="Paris"),
        Sample(input="Return exactly the uppercase word MUSITU, with no punctuation.",target="MUSITU"),
    ]),solver=actual_gateway(),scorer=exact())
