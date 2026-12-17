"""DUET-100 / P-C100: contrato headless dos workers.
Flags proibidas são comparadas argumento a argumento (o texto da tarefa e caminhos com "-y"
não recusam o worker) e flags com o mesmo efeito das proibidas também são recusadas."""
import unittest
from pathlib import Path

from ai_coordinator import cli
from ai_coordinator.contracts import validate_headless_arguments

CODEX_OK = ["codex", "exec", "--sandbox", "read-only", "--ephemeral", "-c", 'approval_policy="never"']
CLAUDE_OK = ["claude", "--print", "--tools", "", "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}']


def built(client, model, prompt="Resuma.", final="/home/u/.aic/tasks/t/runs/r/final-0.md", extra=()):
    cfg = {"launchers": {client: ["/bin/true", *extra]}, "availability": {"opencode_cli_major": 2}}
    cmd, _ = cli.worker_args(cfg, {"client": client, "model": model}, Path(final), prompt)
    return cmd


class TestC100HeadlessContract(unittest.TestCase):
    def assertRefused(self, client, cmd, fragment):
        with self.assertRaises(ValueError) as ctx:
            validate_headless_arguments(client, "worker", cmd)
        self.assertIn(fragment, str(ctx.exception))

    def test_01_opencode_task_text_citing_flag_is_accepted(self):
        for text in ("Revise: nunca use --dangerously-skip-permissions.", "Explique por que --auto-approve e perigoso."):
            validate_headless_arguments("opencode", "worker", built("opencode", "openai/m", prompt=text))

    def test_02_codex_path_with_dash_y_is_accepted(self):
        for final in ("/home/maria-yasmin/.aic/tasks/t/runs/r/final-0.md", "/srv/my-yard/aic/final-0.md"):
            validate_headless_arguments("codex", "worker", built("codex", "gpt-5", final=final))

    def test_03_codex_model_with_dash_y_is_accepted(self):
        validate_headless_arguments("codex", "worker", built("codex", "gpt-5-yolo-preview"))

    def test_04_exact_forbidden_flags_still_refused(self):
        self.assertRefused("codex", CODEX_OK + ["-y"], "-y (codex)")
        self.assertRefused("codex", CODEX_OK + ["--yolo"], "--yolo (codex)")
        self.assertRefused("codex", CODEX_OK + ["--approval-policy=always"], "--approval-policy=always (codex)")
        self.assertRefused("claude", CLAUDE_OK + ["--allow-all"], "--allow-all (claude)")
        self.assertRefused("opencode", ["opencode", "run", "--auto-approve", "x"], "--auto-approve (opencode)")

    def test_05_long_flag_with_equals_value_refused(self):
        self.assertRefused("claude", CLAUDE_OK + ["--dangerously-skip-permissions=true"], "--dangerously-skip-permissions (claude)")
        self.assertRefused("opencode", ["opencode", "run", "--auto-approve=1", "x"], "--auto-approve (opencode)")

    def test_06_codex_bypass_flags_refused(self):
        self.assertRefused("codex", built("codex", "gpt-5", extra=["--dangerously-bypass-approvals-and-sandbox"]),
                           "--dangerously-bypass-approvals-and-sandbox (codex)")
        self.assertRefused("codex", built("codex", "gpt-5", extra=["--full-auto"]), "--full-auto (codex)")

    def test_07_codex_config_overrides_refused(self):
        self.assertRefused("codex", built("codex", "gpt-5", extra=["-c", 'sandbox_mode="danger-full-access"']),
                           "Override de sandbox proibido em execucao segura: danger-full-access")
        self.assertRefused("codex", built("codex", "gpt-5", extra=["--config", "approval_policy=on-request"]),
                           "Override de aprovacao proibido em execucao segura: on-request")
        self.assertRefused("codex", CODEX_OK + ["-c", "approval_policy='untrusted'"],
                           "Override de aprovacao proibido em execucao segura: untrusted")

    def test_08_codex_config_controls_accepted(self):
        validate_headless_arguments("codex", "worker", built("codex", "gpt-5", extra=["-c", "model_verbosity=low"]))
        validate_headless_arguments("codex", "worker", CODEX_OK + ["-c", "sandbox_mode='read-only'"])
        validate_headless_arguments("codex", "worker", built("codex", "gpt-5"))

    def test_09_claude_permission_mode(self):
        self.assertRefused("claude", built("claude", "sonnet", extra=["--permission-mode", "bypassPermissions"]),
                           "Valor proibido para --permission-mode em worker headless: bypassPermissions")
        self.assertRefused("claude", CLAUDE_OK + ["--permission-mode=acceptEdits"],
                           "Valor proibido para --permission-mode em worker headless: acceptEdits")
        validate_headless_arguments("claude", "worker", built("claude", "sonnet", extra=["--permission-mode", "plan"]))

    def test_10_claude_tool_grants_refused(self):
        self.assertRefused("claude", built("claude", "sonnet", extra=["--allowedTools", "Bash"]), "--allowedTools (claude)")
        self.assertRefused("claude", CLAUDE_OK + ["--allowed-tools=Bash"], "--allowed-tools (claude)")
        self.assertRefused("claude", built("claude", "sonnet", extra=["--add-dir", "/"]), "--add-dir (claude)")

    def test_11_claude_extra_mcp_config_refused(self):
        self.assertRefused("claude", built("claude", "sonnet", extra=["--mcp-config", "/home/u/mcp.json"]),
                           "Valor proibido para --mcp-config em worker headless: /home/u/mcp.json")
        self.assertRefused("claude", CLAUDE_OK + ['--mcp-config={"mcpServers":{"x":{}}}'], "Valor proibido para --mcp-config")
        validate_headless_arguments("claude", "worker", built("claude", "sonnet"))

    def test_12_existing_behaviour_kept(self):
        self.assertRefused("codex", ["codex", "exec", "prompt"], "obrigatorio")
        self.assertRefused("codex", CODEX_OK + ["--sandbox", "write-all"], "Override de sandbox proibido em execucao segura: write-all")
        self.assertRefused("claude", CLAUDE_OK[:1] + ["--print", "--tools", "Bash"], "Habilitacao de ferramentas proibida")
        self.assertRefused("agy", ["agy", "run"], "nao suporta")
        validate_headless_arguments("claude", "worker", ["claude", "--print", "--tools", "", "prompt"])


if __name__ == "__main__":
    unittest.main()
