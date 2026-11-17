from src.agents.serving import vllm_command


def test_serving_starts_complete_cli_with_tool_parser():
    cmd = vllm_command("model", "hermes", 4096)
    assert cmd[:3] == ["vllm", "serve", "model"]
    assert cmd[cmd.index("--tool-call-parser") + 1] == "hermes"
    assert cmd[cmd.index("--max-model-len") + 1] == "4096"
    assert "--enable-auto-tool-choice" in cmd
