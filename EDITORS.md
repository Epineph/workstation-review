# R and workstation editor settings

These are opt-in examples for Arch Linux. Test them with the included
`sample` folder first. Merge only the desired entries into existing
configuration and keep a copy of each original file. The examples contain
no login details. The optional [Linux helper](SHUTDOWN.md) requests a shutdown
hold during active work in supported agent sessions.

| Editor | R integration | First check |
| --- | --- | --- |
| VS Code | Native R for background tasks and **radian** for the interactive console | Create an R terminal and source the sample |
| RStudio | Native R console, optional clean-start preferences | Open the sample project and source `R/check.R` |
| Sublime Text | Saved-file checks via an optional local build system | Run the R syntax check on `R/check.R` |
| Neovim or NvChad | R console and script runner, optional R.nvim, on-demand Codex and Copilot commands | `:ProjectRFile` then `:ProjectR` |
| Geany | R file type, two spaces, project-root Execute action | Open the sample as a Geany project and press F5 on `R/check.R` |
| IntelliJ IDEA | External Tool for a saved R script, optional JetBrains R plugin | Run the tool on `R/check.R` |

## Back up and restore local settings

Use the [configuration snapshot helper](linux/config-snapshot.py) from the
bundle root on Linux. Pass paths relative to your home directory. Include
planned new files if a rollback should remove them. Do not include
authentication stores, session history, or research data.

```bash
snapshot=$(python3 linux/config-snapshot.py backup \
  .config/Code/User/settings.json \
  .config/rstudio/rstudio-prefs.json) &&
  printf '%s\n' "$snapshot"
```

Keep the printed path. Snapshots live outside Git under
`~/.local/state/workstation-config-backups/`. Preview before restoring, then
save your work and close the affected editors before applying the restore.

```bash
python3 linux/config-snapshot.py restore "$snapshot"
python3 linux/config-snapshot.py restore "$snapshot" --apply
```

The restore verifies the original snapshot and saves another snapshot of the
current files before replacing or removing anything. It does not uninstall
packages or restore settings that were not listed.

## Use one R installation

1. On the workstation, compare `command -v R`, `command -v Rscript` and
   `R RHOME`. The examples assume `/usr/bin/R` and `/usr/bin/Rscript`. If
   yours differ, update those paths together. Neovim uses the first matching
   executables on its own PATH. Check `:echo exepath('R')` and
   `:echo exepath('Rscript')`. A GUI started outside Zsh can have a different PATH.
2. Open the **sample** directory as the project root, not its `R` subdirectory.
   From that directory, run `Rscript R/check.R` or enter
   `source("R/check.R")` in an R console. The check uses synthetic values,
   writes and removes a temporary PDF, and prints R version, home, working
   directory and first library. Expect a mean of 2.5. Compare the output
   across editors. Paths can contain personal details, so review before sharing.
3. For an existing trusted analysis, open the directory that holds its
   `renv.lock` and project startup file. In each interactive session, compare
   `getwd()`, `R.home()`, `.libPaths()` and `renv::status()`. Investigate
   differences before changing the lockfile. A lockfile alone does not activate
   a project. Avoid `--vanilla` for routine project execution when relying on
   `.Rprofile` for activation. Opening untrusted projects can run startup code.
4. The kit's `scripts/install-r-packages.R` provisions `languageserver`,
   `lintr` and `renv` as user tools. Analysis packages belong in the project.
   If isolation hides an editor helper, check the library used by that editor
   before adding anything to a study's dependencies. Keep a single R version
   per project and independent R processes per editor. Objects are not shared.

## VS Code and radian

Use the `REditorSupport.r` extension with the kit's tooling environment.
Choose **one** snippet based on the settings offered by your installed extension.

- [radian.json](vscode/radian.json) uses `r.executablePath`, `r.consolePath`
  and `r.consoleArgs`, as in the
  [upstream extension manifest](https://github.com/REditorSupport/vscode-R/blob/master/package.json).
- [radian-legacy.json](vscode/radian-legacy.json) uses `r.rpath.linux`,
  `r.rterm.linux` and `r.rterm.option` for older versions and matches the
  path keys emitted by `codex-arch-kit/scripts/configure-dev.py:155–166`.

Merge into **user** settings on the workstation. Preserve any unrelated
properties inside `[r]`. If `XDG_DATA_HOME` is customized, use the actual
absolute path to the executable below instead of the default in the snippet.

```bash
tools="${XDG_DATA_HOME:-$HOME/.local/share}/codex-arch-kit/venv"
"$tools/bin/radian" --r-binary=/usr/bin/R --version
```

If that executable is missing, preview the kit's tooling plan before installing
anything. The kit uses its own virtual environment. Running the old pipx
installer as well would create another radian for the editor to find.

Both snippets explicitly select the native R binary for radian and enable
bracketed paste. They set `r.alwaysUseActiveTerminal` to false, differing
from the kit's current default at `config/vscode/settings.json:50`. This
avoids deliberately routing R lines to whichever terminal happens to be
active, especially a shell or agent terminal. Keep R format-on-save disabled.

With `sample` open, run **R: Create R terminal** from the Command Palette.
Check that radian starts. Use `source("R/check.R")` and send a selected
line with Ctrl+Enter. A debug console, notebook or plain integrated shell
does not test the R terminal. On Windows, select the native R executable
and the kit's `%LOCALAPPDATA%\codex-arch-kit\venv\Scripts\radian.exe`
using resolved Windows paths. The supplied files target Linux.

## Neovim and NvChad

The [NvChad starter](https://github.com/NvChad/starter) is a configuration
that imports NvChad as a plugin. Its installation can stay short. Only
maintain the customization you actually use. No personal NvChad Lua tree or
`qqw` definition was present in the selected checkouts.

Avoid running `UserScripts/setup-nvim.sh` over NvChad. It starts with a
prose line, uses vim-plug, and overwrites `~/.config/nvim/init.vim` at
line 47. Its copy in `sh-scripts` is identical. A Lua-based NvChad setup
already has its own entry point and plugin manager.

**Try the commands without installing anything into your profile.** Use
Neovim 0.11+ with `sample` as the working directory. From the bundle root
on Linux, run these two commands in the same terminal.

```bash
cd sample
nvim --clean -c 'luafile ../nvim/after/plugin/project-tools.lua' R/check.R
```

| Command | Action |
| --- | --- |
| `:ProjectRFile` | Run the saved, unmodified .R file using Rscript in a new terminal tab |
| `:ProjectR` | Start native R in a terminal tab. Use `source("R/check.R")` there |
| `:ProjectCodex` | Confirm the directory and executable, then start the Codex CLI |
| `:ProjectCopilot` | Confirm the directory and executable, then start the GitHub Copilot CLI |

The two AI commands detect `~/.local/bin/workstation-agent` on Linux.
[Install the helper and review its hooks](SHUTDOWN.md) for automatic
shutdown and reboot protection. If the helper is missing, the confirmation
explicitly asks whether to proceed without protection.

Each launch uses `:pwd`. Review that path, especially when working with
clinical or personal data. Each AI command needs its corresponding installed
and authenticated CLI. These are interactive terminal integrations. No
inline completion or separate API key is configured. The Lua code sends no
buffer text and adds no permissions. The chosen agent may still inspect files
according to its own access rules. Keep private datasets outside its working
scope. Close a CLI with its normal exit command. In a Neovim terminal use
Ctrl+\\ followed by Ctrl+N to return to Normal mode.

For regular use, run `:echo stdpath('config')` in the target Neovim instance.
Place [project-tools.lua](nvim/after/plugin/project-tools.lua) under
`after/plugin/` in that directory. Restart and check `:command ProjectRFile`.
If your distribution disables after-plugins, source the file explicitly once
from your user Lua configuration. Existing commands with the same names
are left alone. Remove this one file to withdraw the commands on restart.

**Optional NvChad trial.** If the starter is not installed yet, use an
unused name for a separate profile. No existing Neovim directory needs to
be removed. The first launch installs plugins, so review the starter first.

```bash
trial="${XDG_CONFIG_HOME:-$HOME/.config}/nvim-r-trial"
if [[ ! -e "$trial" && ! -L "$trial" ]]; then
  git clone https://github.com/NvChad/starter.git "$trial" &&
    NVIM_APPNAME=nvim-r-trial nvim
fi
```

For line and selection sending, the object browser and an R-aware console,
review [project-r.lua](nvim/optional/project-r.lua). Add it as
`lua/plugins/project-r.lua` in a trial starter which imports `plugins`.
Use `<LocalLeader>rf` in an R buffer to start its session. Use either that
session or `:ProjectR` for a given analysis. They have separate workspaces.
[R.nvim dependencies](https://github.com/R-nvim/R.nvim/blob/main/doc/R.nvim.txt)
include Neovim 0.11.4+, R 4.1+, make, a C compiler, Tree-sitter CLI, R
parser, and plugin submodules. Add the CSV parser for data views and YAML
for R Markdown or Quarto. First use can build native code and install the
`nvimcom` package. Trial it outside a research project before adopting it.

## Geany

Merge [filetypes.r](geany/filedefs/filetypes.r) into the user file of the
same name in `${XDG_CONFIG_HOME:-$HOME/.config}/geany/filedefs/`.
If the first Execute slot is already customized, use **Build → Set Build
Commands** and a free Execute slot. Reload configuration or restart.

Choose R as the file type. Set the project base directory to `sample`.
The command uses `%d/%f` for the full file path and `%p` as the working
directory. Without an open project, Geany can substitute the script directory
for the root. The sample detects this. Geany interpolates paths into shell
commands. Use only trusted paths without shell metacharacters in this
example. The command supports spaces. The result is a batch Rscript run.
An interactive console, completion and inline plots require extra tooling.

Reference: [Geany build commands and filetype settings](https://github.com/geany/geany/blob/master/doc/geany.txt).

## IntelliJ IDEA

Under **Settings → Tools → External Tools** create an entry named
**Run saved R file**. The [tool scheme](idea/Project-R.xml) contains the same
values for review. The settings UI is the easiest way to preserve any
existing external tools.

| Field | Value |
| --- | --- |
| Program | `/usr/bin/Rscript` |
| Arguments | `"$FilePath$"` |
| Working directory | `$ProjectFileDir$` |

Open `sample` as the project, save `R/check.R`, and run the tool on that
file. This works independently of native R plugin availability. For code
insight and debugging, check whether the
[JetBrains R plugin](https://github.com/JetBrains/Rplugin) is offered for
your exact IDEA build and edition. Choose the same native R interpreter if
available. Marketplace compatibility was not verified. Do not downgrade
your IDE solely to enable this plugin.

## RStudio and JupyterLab

For a clean default workspace in RStudio, set `load_workspace` to `false`
and `save_workspace` to `"never"` in `~/.config/rstudio/rstudio-prefs.json`.
Project preferences can override these. Existing `.RData` files are not
deleted; save any objects you need explicitly before closing a session.

If you use RStudio, open the same project and run the sample in the R
console. Keep the `UserScripts` RStudio IPC experiment separate. It changes
a Copilot indexing preference, not the R interpreter. For notebooks, use
an [IRkernel](https://github.com/IRkernel/IRkernel) registered with the intended
R and Jupyter installation. Confirm the kernel's working directory and
library in the notebook. Building the checked-out JupyterLab source is
unnecessary for that workflow.

## Sublime Text

On a profile with **Workstation Checks** installed, select the build system
and use **Tools > Build With** to choose a check for the saved file. The R
check parses the script without running it. The TypeScript check uses the
project's own `node_modules/.bin/tsc` and requires a saved Sublime project
file at the project root. Other checks use the installed command-line tools.

## Verification

- R 4.5.0 and radian 0.8.0 ran the calculation and PDF test in a disposable
  project whose path contained a space. Both VS Code snippets were checked
  against upstream setting names. Both sets of console arguments ran with
  the test binary path substituted.
- Neovim 0.13.0 loaded the Lua file headlessly. Its real Rscript and
  interactive R commands passed the same test. Stand-in executables
  verified both agent launches from the project directory, with no supplied
  prompt, and cancellation of the Codex confirmation. The R.nvim option
  table was tested with a stub. A full NvChad plugin install was not run.
- The Geany file and IDEA XML were parsed. Their command and directory
  substitutions were simulated and the resulting scripts ran with the real
  temporary Rscript. The editor GUIs, plugin marketplaces, live agent
  accounts, Windows paths and a real research environment were not tested.
- The [job launcher](linux/hold-job.sh) passed Bash syntax, ShellCheck and
  shfmt. A stand-in inhibitor verified denial handling, argument boundaries,
  overlapping job lifetimes and propagation of a failure exit code. Actual
  logind policy and cancellation on your workstation remain host checks.
