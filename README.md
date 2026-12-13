# Workstation setup and repository review

**Start here**  [Protect active agent jobs on Linux](SHUTDOWN.md) ·
[Set up R and editors](EDITORS.md)

Cloud and local setup are separate. The cloud installation draft was updated
to use `/workspace` and retain Copilot CLI 1.0.125. The user publishes the
draft in environment settings. The local helper runs on the Linux PC whose
shutdown and reboot should be inhibited. No repository push is involved.

**Recommendation**  Maintain three projects for day-to-day use. Put workstation
setup in `codex-arch-kit`, recovery in `codex-config-lab`, and independent
utilities in `UserScripts`. A shared editor workspace can open all three.
Give each file that gets installed one owner, even when several tools use it.

Review of the eight selected checkouts on 13 December 2026. Paths and line
numbers refer to these revisions. The [editor guide](EDITORS.md) accompanies
the candidate files in this folder. They have not been installed.

## Address these first

1. **Cloud draft corrected.** The previous installation script changed
   into a removed checkout. The revised installer ran twice in a temporary
   home and passed the current-instance version check. Review the saved
   draft and publish through the product. A new task has yet to be verified.
2. **Protect existing R profiles.** `UserScripts/R_arch_dev_env.sh:181–205`
   contains writes that replace `~/.Renviron` and `~/.Rprofile` and pin a
   library directory for R 4.3. Bash syntax checking fails at line 205.
   Correcting that syntax alone would leave the destructive writes in place.
   Keep the script out of bootstrap. Use the kit's R tooling and project
   environments instead.
3. **Choose one VS Code writer.** `setup-vs-config/setup-vs-bin.sh:42,369,592,685–698`
   defaults to backups off, replaces settings and keybindings, and selects
   Black at line 471. The kit merges settings, uses Ruff, and leaves keybindings
   alone. Running both makes outcomes depend on order. Preserve existing
   keybindings and review individual additions first.
4. **Separate holds from shutdown actions.** The scheduler in
   `UserScripts/useful_scripts/schedule-power.sh:46–48,187–214,300–307`
   uses a single per-user PID, inhibits idle and sleep, and ends with a power
   action. The script writes its PID before re-executing under the inhibitor.
   The child can see the live wrapper as a competing schedule. The forced
   power script `UserScripts/force‐powerctl.sh:220–239` can escalate after a
   blocked shutdown. Exclude both from agent workflows. A hold never schedules
   a power action. See [job lifetime](#job-lifetime).

## What to keep and what to combine

| Checkout | Decision | Scope and evidence |
| --- | --- | --- |
| `codex-arch-kit` · `33fabbc` | Keep as the maintained workstation installer | `setup-dev.sh` and `setup-dev.ps1` plan by default. Keep platform packages, common editor tools, the normal Codex baseline, and optional editor configurations here. `docs/codex-context.md` already calls for small platform adapters, shared manifests and host trials. |
| `codex-config-lab` · `f9bf6ca` | Keep independently usable | Its stdlib-only diagnostics, separate `CODEX_HOME`, separate VS Code data and extension directories, backups and restoration must still work when the normal setup breaks. Keep single-agent recovery and temporary CLI probes here. |
| `UserScripts` · `70914eb` | Keep as the utility collection | Group tools by purpose. Retain the tested inventory, encryption, download and disk-report tools. Keep manual host operations, RStudio IPC, backups, power and rescue tooling out of editor installation. Preserve the relative link from `archiso-lvm-rescue` to `lvm_scripts`. |
| `setup-vs-config` · `aa78630` | Transfer selected features to the kit | Retain optional language packs, selected shortcuts and extension checks. The kit already has a preview and handles editor variants. Keep the old repo available until a fresh profile and an existing customized one pass the same checks. |
| `initiate_git` · `6e5cdc6` | Retire the separate installer if still unused | The only script hardcodes a personal path, creates a public repository and pushes to `main`. This checkout uses `master`. If still useful, put a parameterized helper in `UserScripts/git_scripts` with guarded directory changes and explicit, separate publish and push operations. |
| `my_R_config` · empty | Defer | Keep common editor tooling in the kit. Give each analysis its own dependencies, lockfile, data rules and startup policy. A separate repo becomes useful for a reusable R package or independently maintained profiles. |
| `pwsh_conf` · empty | Defer | The kit owns PowerShell installation and analyzer defaults. Keep Windows helpers in `UserScripts`. An independently deployed PowerShell module or profile could justify its own repository later. |
| `jupyterlab` · `8c534ec08` | Keep the upstream fork separate | The latest commit adds a notebook to the JupyterLab source tree. Use an installed JupyterLab with an R kernel for analysis. Review notebook outputs for private data before any move. The fork only needs to be in the daily workspace for upstream development. |

The earlier `git-copilot-config` and `github-mcp-server` checkouts were removed.
This review used the earlier launcher context only. Keep any future Copilot
permissions specific to the current project. Opening many folders in an editor
does not grant a reason to authorize writes across all of them. A server fork
is a separate development project. The kit's two uninitialized submodules,
`codex-session-capture` and `repo-maintainer-lab`, were not inspected. Compare
the former against `UserScripts/useful_scripts/codex-*` before choosing one
capture implementation. Keep recording opt-in and transcripts local.

## How to migrate without losing behavior

**First, consolidate ownership.** The kit's two reference scripts
`install-vscode-settings.sh` and `setup-vscode.sh` each match two copies in
`UserScripts` byte for byte. The two versions of `setup-vs-bin.sh` in
`UserScripts` differ from the standalone repo only in the latter's additional
`--force` on `pipx install radian`. Avoid deploying any of these in parallel.
The kit's isolated Python environment should supply radian.

The kit has 11 VS Code extensions. The older list has 26, with 10 in common.
Keep the kit's core and add only the groups you need. Start with Markdown,
LaTeX, YAML and Lua, then add Rust or Java and C/C++ tools if needed. Keep
GitLens, Remote SSH, themes and Docker optional. Avoid enabling a second
Python formatter. Validate extension availability on the selected editor
distribution, including Code OSS. Trial each existing keybinding for conflicts
in a disposable editor profile before adopting it.

**Next, keep recovery independent.** The lab's `apply --write` is a complete
replacement, as documented at `codex-config-lab/README.md:156–164`. It can
remove the kit's custom agent, MCP and feature settings from the active TOML.
The kit merges its managed values (`configure.py:197–225`). Use a lab-specific
target first. The lab's development preset also allows shell networking while
the kit's baseline disables it. Preserve this distinction in tests.

The lab validates both of its own presets but flags both effort fields in
the kit's `config.toml`. Its fixed list stops at `xhigh`, while the kit's
baseline uses `max` and its installer checks the installed client. Treat
this as a version and policy difference. Check syntax separately from
client compatibility and avoid having the lab rewrite a working installation.

**Then, reduce duplicate maintenance.** Of 261 paths under `UserScripts/sh-scripts`
with a same-named root file, 259 have identical Git contents. The equivalents
are 73 of 73 under `py-scripts` and 118 of 139 under `useful_scripts`.
For each family, choose the tested implementation, check callers and preserve
the installed command name. `save-scripts.sh` strips the last extension.
Check collisions before changing its inputs. Keep divergent versions until
their flags, exit statuses, side effects and installed names are compared.
Avoid mass moves, wildcard installation and automatic deletion.

**Finally, simplify the workspace.** The existing `git-copilot-config.code-workspace`
still lists the eight selected folders despite its old name. A small daily
workspace can open the three active folders and the current analysis.
Keep the lab's own workspace for recovery. Keep one short project note in
each active repo and one cross-project decision list in the kit.

## Job lifetime

Use [the updated Linux launcher](SHUTDOWN.md) to start and release a hold
automatically for each active agent job. The interactive launcher uses local
CLI hooks. The direct launcher runs foreground jobs under `systemd-inhibit`.
Keep these small helpers together if you later move them to `UserScripts`.
Keep the kit responsible for how to install them.

## Checks and boundaries

The cloud machine was Debian. The lab passed 11 tests. The kit's check script
passed 22 tests and skipped five Arch-only cases. ShellCheck, shfmt, Ruff, R
syntax and the kit's dry configuration preview passed. PowerShell was absent.
No pacman, Windows installation, real power transition or system inhibitor
was run. The review covered project plans, representative scripts, file
inventories and focused checks. It was not a line-by-line audit of every
utility or the upstream JupyterLab source.

An isolated Zsh test reproduced a temporary Codex path losing precedence when
the kit's completion loader prepends `~/.local/bin` at `configure.py:236–250`.
For an exact probe, run `"$CODEX_PROBE_DIR/node_modules/.bin/codex" --version`.
For an interactive test, prepend the trusted private probe directory after
the last PATH edit in that temporary session and check `whence -a codex`.
Keep the permanent Zsh startup files stable. Line numbers are unnecessary.

See [editor verification](EDITORS.md#verification) for the R and agent tests.
The [systemd manual](https://github.com/systemd/systemd/blob/main/man/systemd-inhibit.xml)
describes the lifetime of an inhibitor.
