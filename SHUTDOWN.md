# Protect active agent work on Linux

This protects the **local PC running the agent**. A cloud agent on a different
machine cannot hold your PC. Arch Linux with systemd-logind, Bash, Python 3.10+
and your installed Codex or GitHub Copilot CLI are the targets.

The launcher asks logind to block normal shutdown and reboot. There is no timer,
shutdown command, post-job grace period or automatic reboot. Suspend and idle
locking are unaffected. A forced shutdown, an administrator override or a power
failure can still interrupt work.

## First use

Extract the ZIP, open a terminal in `workstation-review` and run the preview.

```bash
python3 linux/workstation-agent setup codex copilot
```

When the paths look right, create the missing local files.

```bash
python3 linux/workstation-agent setup codex copilot --apply
```

Use just `codex` or `copilot` if you only use one. No sudo is needed. The setup
adds `workstation-agent` and `hold-job.sh` to `~/.local/bin` and writes the
selected hooks to `~/.codex/hooks.json` or
`~/.copilot/hooks/workstation-hold.json`. It respects `CODEX_HOME` and
`COPILOT_HOME`. If a target differs, setup stops before writing anything.
See [existing files](#existing-files) below.

For Codex, start the launcher, open `/hooks` and review the local commands.
Enable the expected hooks if the CLI marks them untrusted. For Copilot, check
`/env` and the CLI's hook settings. Avoid enabling unfamiliar hooks.
If the client or policy disables hooks, use the direct job mode below.

```bash
# Start one interactive client at a time in the intended project.
~/.local/bin/workstation-agent codex
# Or
~/.local/bin/workstation-agent copilot
```

The updated [Neovim integration](nvim/after/plugin/project-tools.lua) detects
the installed helper automatically. `:ProjectCodex` and `:ProjectCopilot`
use it after launch confirmation. The R commands are unchanged. In other
editors, run the launcher from a local integrated terminal. Plain CLI commands,
independent IDE extensions and remote sessions are outside this launcher.

## What happens during work

- **Idle**. Opening the CLI alone requests no hold.
- **Start**. The prompt hook requests one `shutdown` inhibitor. A subagent
  start with its own identifier requests a separate one. No prompt text is
  sent to logind. Approval for the work remains with the user and client.
- **Finish**. The matching stop hook releases just that job. An interruption
  event in Codex releases its turn. Ending a session cleans up its remaining
  holds. Exiting the launched client releases all its remaining holds.
- **Overlap**. A and B have independent locks. A finishing leaves B protected.
  No global PID file or process-name kill is used.

The interactive mode follows client events. A turn waiting for tool approval
may still count as active. A missing stop event can leave a hold until the CLI
exits. Disabled, untrusted or blocked hooks can leave a turn unprotected.
Copilot may continue after a prompt hook fails. These hooks are a convenience
and cannot enforce an operating system policy.

## Verify on your PC

In a second terminal, inspect the list while the client is idle, during work,
and after completion.

```bash
systemd-inhibit --list
```

Look for `job-codex-…` or `job-copilot-…` with `shutdown` and `block`.
With two active jobs, completing one should remove only its own entry.
Leave unrelated entries alone. No shutdown or reboot test is needed.

## Direct job mode

For a job that must only start once the hold has been granted, use a foreground
command. The examples below are alternatives. Choose the one you need.

```bash
~/.local/bin/workstation-agent codex exec "Review this project's README"
~/.local/bin/workstation-agent copilot -p "Review this project's README"
~/.local/bin/hold-job.sh analysis -- Rscript analysis.R
```

When the first CLI argument is `exec` or `review` for Codex or `-p` or
`--prompt` for Copilot, the wrapper runs the command directly under
`systemd-inhibit`. This works independently of the prompt hooks.
For other argument layouts, use `hold-job.sh LABEL -- COMMAND ...`.
If logind refuses the lock, the foreground job will not start. Do not
background the real work inside the command. Do not put an entire idle editor
or an indefinite sleep under this wrapper.

## Existing files

If you already maintain hook files, use a preview followed by the tools-only
installation. If the **executables** conflict, inspect those first.

```bash
python3 linux/workstation-agent setup codex copilot --tools-only
python3 linux/workstation-agent setup codex copilot --tools-only --apply
python3 linux/workstation-agent hooks codex
python3 linux/workstation-agent hooks copilot
```

The last two commands print fragments. Back up your hook files and merge each
event's handlers into the matching array once. Keep the two clients' formats
separate. Restart and check trust. The commands do nothing in sessions without
the launcher's local control socket.

To withdraw the integration, exit the launched clients, remove only the
matching hook entries and then remove only the two installed helper files if
they are yours. Preserve all unrelated settings.

## Verification included

`python3 -I linux/test-holds.py -v` runs six tests in temporary homes with
stand-in clients and a fake inhibitor. It never requests a real lock.
The Codex app server discovered the six generated hook events with no errors
or warnings in an isolated home. The hooks initially required trust.
The actual workstation, live prompts, Copilot dispatch and logind permissions
remain local checks.
