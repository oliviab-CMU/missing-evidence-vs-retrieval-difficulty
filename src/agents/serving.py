"""Pure serving-command construction, testable without Modal/GPU imports."""
def vllm_command(model: str, parser: str, max_model_len: int = 16384) -> list[str]:
    if not model or not parser or max_model_len < 1:
        raise ValueError("model, tool parser, and positive context size are required")
    return ["vllm", "serve", model, "--host", "0.0.0.0", "--port", "8000",
            "--max-model-len", str(max_model_len), "--gpu-memory-utilization", "0.90",
            "--enable-auto-tool-choice", "--tool-call-parser", parser]
