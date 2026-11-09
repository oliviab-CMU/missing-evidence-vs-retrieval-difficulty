from src.agents.harness import Harness
def make_harness(llm, max_turns: int = 15) -> Harness:
    return Harness(llm, policy="standard", max_turns=max_turns)
