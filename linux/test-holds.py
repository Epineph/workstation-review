"""Exercise the launcher with simulated local CLIs and a fake logind client."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().with_name("workstation-agent")

FAKE_LOCK = r"""#!/usr/bin/python3 -I
import os, subprocess, sys
from pathlib import Path
args = sys.argv[1:]
assert args[:3] == ["--no-ask-password", "--what=shutdown", "--mode=block"]
assert args[3].startswith("--who=job-") and args[5] == "--"
if os.getenv("DENY"):
    sys.exit(12)
token = Path.home() / args[3]
token.touch(exist_ok=False)
try:
    sys.exit(subprocess.run(args[6:]).returncode)
finally:
    token.unlink()
"""

FAKE_CLIENT = r"""#!/usr/bin/python3 -I
import json, os, subprocess, sys
from pathlib import Path
cli = Path(sys.argv[0]).name
codex = cli == "codex"
if len(sys.argv)>1:
    assert sys.argv[2:] == ["a b", "literal;$HOME"]
    assert len(list(Path.home().glob("--who=*"))) == 1
    print("job ran")
    sys.exit(7)
path = ".codex/hooks.json" if codex else ".copilot/hooks/workstation-hold.json"
hooks = json.loads((Path.home()/path).read_text())["hooks"]
print("idle", flush=True)
for record in sys.stdin:
    name, data = json.loads(record)
    item = hooks[name][0]
    cmd = item["hooks"][0]["command"] if codex else item["bash"]
    result = subprocess.run(["/bin/bash", "-c", cmd], input=json.dumps(data),
                            capture_output=True, text=True, timeout=5)
    print(result.returncode, flush=True)
"""


class HoldTests(unittest.TestCase):
  def setUp(self):
    local = tempfile.TemporaryDirectory(prefix="job test ")
    self.addCleanup(local.cleanup)
    self.home = Path(local.name)
    self.env = {"HOME": local.name, "PATH": local.name}
    for name in ("codex", "copilot", "systemd-inhibit"):
      path = self.home / name
      path.write_text(FAKE_LOCK if name == "systemd-inhibit" else FAKE_CLIENT)
      path.chmod(0o700)
    self.launcher = self.home / ".local/bin/workstation-agent"

  def setup_files(self, *args, status=0):
    result = subprocess.run(
      [sys.executable, "-I", SOURCE, "setup", "codex", "copilot", *args],
      env=self.env,
      capture_output=True,
      timeout=5,
    )
    self.assertEqual(result.returncode, status, result.stderr)

  def start(self, client):
    self.setup_files("--apply")
    cli = subprocess.Popen(
      [self.launcher, client],
      env=self.env,
      text=True,
      stdin=subprocess.PIPE,
      stdout=subprocess.PIPE,
      stderr=subprocess.PIPE,
    )
    self.addCleanup(self.close, cli)
    self.assertEqual(cli.stdout.readline().strip(), "idle")
    return cli

  def close(self, cli):
    if cli.poll() is None:
      cli.stdin.close()
      cli.wait(timeout=5)
    for stream in (cli.stdin, cli.stdout, cli.stderr):
      stream.close()

  def count(self, expected):
    self.assertEqual(len(list(self.home.glob("--who=*"))), expected)

  def event(self, cli, event, data, expected, rc=0):
    cli.stdin.write(json.dumps([event, data]) + "\n")
    cli.stdin.flush()
    self.assertEqual(cli.stdout.readline().strip(), str(rc))
    self.count(expected)

  def test_setup_preview_and_conflict(self):
    self.setup_files()
    self.assertFalse(self.launcher.exists())
    hook = self.home / ".codex/hooks.json"
    hook.parent.mkdir()
    hook.write_text('{"hooks":{}}')
    self.setup_files("--apply", status=2)
    self.assertFalse(self.launcher.exists())
    self.setup_files("--apply", "--tools-only")
    self.assertEqual(hook.read_text(), '{"hooks":{}}')

  def test_overlap_idle_and_cleanup(self):
    a = self.start("codex")
    b = self.start("copilot")
    self.count(0)
    root = {"session_id": "one", "turn_id": "t1"}
    other = {"sessionId": "two"}
    self.event(a, "UserPromptSubmit", root, 1)
    self.event(a, "UserPromptSubmit", root, 1)
    self.event(b, "userPromptSubmitted", other, 2)
    self.event(a, "Stop", root, 1)
    self.event(b, "agentStop", other, 0)
    self.event(a, "UserPromptSubmit", root, 1)
    self.close(a)  # missing Stop, e.g. a CLI exiting mid-turn
    self.count(0)

  def test_children_and_interrupt(self):
    cli = self.start("codex")
    root = {"session_id": "one", "turn_id": "t1"}
    child = dict(root, agent_id="a")
    self.event(cli, "UserPromptSubmit", root, 1)
    self.event(cli, "SubagentStart", child, 2)
    self.event(cli, "Interrupt", root, 1)
    self.event(cli, "SubagentStop", child, 0)
    self.event(cli, "UserPromptSubmit", dict(root, turn_id="t2"), 1)
    self.event(cli, "Stop", root, 1)
    self.event(cli, "SessionEnd", root, 0)

  def test_copilot_sessions_and_children(self):
    cli = self.start("copilot")
    a = {"sessionId": "one", "agentId": "a"}
    b = {"sessionId": "two"}
    self.event(cli, "subagentStart", a, 1)
    self.event(cli, "userPromptSubmitted", b, 2)
    self.event(cli, "subagentStop", a, 1)
    self.event(cli, "sessionEnd", a, 1)
    self.event(cli, "sessionEnd", b, 0)

  def test_refused_hook(self):
    self.env["DENY"] = "yes"
    cli = self.start("codex")
    self.event(cli, "UserPromptSubmit", {"session_id": "a"}, 0, rc=2)

  def test_one_shot(self):
    self.setup_files("--apply")
    for start in (["codex", "exec"], ["codex", "review"], ["copilot", "-p"]):
      for deny in ("", "yes"):
        result = subprocess.run(
          [self.launcher, *start, "a b", "literal;$HOME"],
          env={**self.env, "DENY": deny},
          capture_output=True,
          timeout=5,
        )
        self.assertEqual(result.returncode, 12 if deny else 7, result.stderr)
        self.assertEqual(result.stdout.strip(), b"" if deny else b"job ran")
        self.count(0)


if __name__ == "__main__":
  unittest.main()
