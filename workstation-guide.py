#!/usr/bin/python3 -I
"""Walk through the Linux workstation bundle. No elevated privileges needed."""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess as sp
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).absolute().parent
HOME = Path.home()
CONFIG = Path(os.getenv("XDG_CONFIG_HOME") or HOME / ".config")
DATA = Path(os.getenv("XDG_DATA_HOME") or HOME / ".local/share")
STATE = HOME / ".local/state/workstation-guide"
BIN = HOME / ".local/bin"
HASHES = {
    "geany/filedefs/filetypes.r": "bc0abd5e0dc4749e6cdcf36e2a73cda92375469ffbce3778e6e12c8d45816828",
    "idea/Project-R.xml": "531b606c458a777e4a9499fb47ef4ab49fd84ed03d2b10adc3b3c82dd6073ed3",
    "linux/hold-job.sh": "7cb2930f413e50d49effc00bb364ad573dc86a672330cd594939da65e3818448",
    "linux/test-holds.py": "910f7fdaafa00060286b480f217a4f1f9986dc5db4eb02c04b7b47f79f90cd13",
    "linux/workstation-agent": "fda99d51aaae44fd5ca77bd9a94b221de77acac419c9a258b3bd683f4e6e79ee",
    "nvim/after/plugin/project-tools.lua": "18f46c790db7f33a5980a388887116ed85b6383f1d463d595953fee9cc6017c2",
    "nvim/optional/project-r.lua": "6c76f0909bbe9d8b7cc031d1e4dfb95d4a76578c8f4ea4d115c6b02106b32806",
    "sample/R/check.R": "7fd0cc95567d93b230cd6f0f82b628de6915449db29fd9bf8a42be0c0fb034f9",
    "vscode/radian-legacy.json": "00cc21ab18cde4bf5a0573007c9fdd2038721c69ab484fb11c55150ae8502b8c",
    "vscode/radian.json": "eb34ebf0a347a77077e0734eb6dcafdfcee1de235c9a70ccfddc2445e1805d8e",
}
ASSETS = {}
PLAN = {}
READY = set()
NOTES = []
ERRORS = (TypeError, ValueError, OSError, sp.SubprocessError, RecursionError)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def note(message):
    NOTES.append(message)
    print("  •", message)


def ask(message):
    return input(message + " [y/N] ").strip().lower() in ("yes", "y")


def safe(path):
    if not path.is_absolute() or not path.is_relative_to(HOME) or ".." in path.parts:
        raise ValueError(f"Outside your home directory. Left alone — {path}")
    for parent in (path, *path.parents):
        if parent == HOME:
            break
        if parent.is_symlink() or (parent / ".git").exists():
            raise ValueError(f"Link or Git checkout. Left alone — {parent}")


def read(path):
    safe(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None, None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
        or info.st_size > 4_000_000
        or not info.st_mode & 0o200
        or info.st_mode & 0o7022
    ):
        raise ValueError(
            f"Unexpected ownership, permissions, size or file type — {path}"
        )
    return path.read_bytes(), stat.S_IMODE(info.st_mode)


def save(path, before, after):
    """Check again immediately before an atomic write. Never clobber new files."""
    if read(path) != before:
        raise ValueError(f"Changed since preview — {path}")
    data, mode = after
    if data is None:  # undo only, and only for an unchanged file we created
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.flush()
            os.fchmod(out.fileno(), mode)
            os.fsync(out.fileno())
            if read(path) != before:
                raise ValueError(f"Changed since preview — {path}")
            if before[0] is None:
                os.link(tmp, path)
            else:
                os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def apply(items):
    for path, before, after in items:
        if read(path) != before:
            raise ValueError(f"Changed since preview — {path}")
    safe(STATE)
    STATE.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=STATE))
    log = []
    for i, (path, (old, mode), (new, perm)) in enumerate(items):
        if old is not None:
            (folder / str(i)).write_bytes(old)
        log.append(
            [
                str(path),
                mode,
                digest(old) if old is not None else None,
                perm,
                digest(new),
            ]
        )
    (folder / "changes.json").write_text(json.dumps(log))
    print("Private backup and change list in", folder)
    print("Undo these file changes from here with")
    print("  /usr/bin/python3 -I ./workstation-guide.py --undo", folder.name)
    done = []
    try:
        for path, before, after in items:
            save(path, before, after)
            done.append((path, before, after))
            if read(path) != after:
                raise ValueError(f"Verification failed — {path}")
    except BaseException:
        print("Stopped. Restoring unchanged files from this run.")
        for path, before, after in reversed(done):
            try:
                save(path, after, before)
            except ERRORS as exc:
                print("Check backup for", path, exc)
        raise
    print(f"Saved and verified {len(done)} files.")


def undo(name, check):
    if not re.fullmatch(r"\d{8}-\d{6}-[\w-]+", name):
        raise ValueError("Use the backup name printed by the guide.")
    folder = STATE / name
    safe(folder / "changes.json")
    items = []
    for i, (p, mode, old_hash, perm, expected) in enumerate(
        json.loads((folder / "changes.json").read_text())
    ):
        path = Path(p)
        now = read(path)
        old = read(folder / str(i))[0] if mode is not None else None
        if mode is not None and (old is None or digest(old) != old_hash):
            raise ValueError(f"Original backup changed for {path}")
        if now == (old, mode):
            continue
        if now[0] is None or digest(now[0]) != expected or now[1] != perm:
            raise ValueError(
                f"Later edits detected. Undo stopped before any changes — {path}"
            )
        print("Restore" if old is not None else "Remove newly created file", path)
        items.append((path, now, (old, mode)))
    if not items:
        print("Already restored.")
    elif not check and ask("Undo these file changes?"):
        for item in reversed(items):
            save(*item)
        print("Restored. Kept the backup.")


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON keys. Please review this file manually.")
    return obj


def settings(old, wanted):
    """Edit only named VS Code settings, retaining JSONC comments and trailing commas."""
    text = (old or b"{}").decode()
    token = r'"(?:[^"\\]|\\.)*"|//[^\r\n]*|/\*.*?\*/'

    def parse(src):
        clean = re.sub(
            token,
            lambda m: m[0] if m[0][0] == '"' else " " * len(m[0]),
            src,
            flags=re.DOTALL,
        )
        clean = re.sub(
            r'"(?:[^"\\]|\\.)*"|,(?=\s*[}\]])',
            lambda m: " " if m[0] == "," else m[0],
            clean.replace("\ufeff", " ", 1) if clean.startswith("\ufeff") else clean,
        )
        return clean, json.loads(
            clean, object_pairs_hook=unique
        ) if clean.strip() else {}

    clean, obj = parse(text)
    if not isinstance(obj, dict):
        raise TypeError("Expected a JSON settings object")
    if not clean.strip():
        text += "\n{}"
        clean, obj = parse(text)
    edits = []
    decoder = json.JSONDecoder()

    def skip(i):
        return re.compile(r"\s*").match(clean, i).end()

    def patch(start, current, extra, indent):
        spans = {}
        pos = skip(start + 1)
        for key in current:
            _, pos = decoder.raw_decode(clean, pos)
            value = skip(skip(pos) + 1)
            _, end = decoder.raw_decode(clean, value)
            spans[key] = (value, end)
            pos = skip(skip(end) + 1)
        add = []
        for key, value in extra.items():
            val = json.dumps(value, ensure_ascii=False)
            if key not in spans:
                add.append(json.dumps(key) + ": " + val)
            elif key == "[r]":
                if not isinstance(current[key], dict):
                    raise ValueError("Check existing [r] settings")
                # Keep personal formatting choices.
                patch(
                    spans[key][0],
                    current[key],
                    {k: v for k, v in value.items() if k not in current[key]},
                    indent + "  ",
                )
                continue
            elif json.dumps(current[key]) != json.dumps(value):
                edits.append((*spans[key], val))
            current[key] = value
        if add:
            prefix = "\n" + indent
            edits.append(
                (
                    start + 1,
                    start + 1,
                    prefix
                    + ("," + prefix).join(add)
                    + ("," if spans else "\n" + indent[:-2]),
                )
            )

    patch(skip(0), obj, wanted, "  ")
    for a, b, val in sorted(edits, reverse=True):
        text = text[:a] + val + text[b:]
    if parse(text)[1] != obj:
        raise ValueError("Could not verify the merged settings")
    return text.encode()


def hooks(old, client):
    fragment = json.loads(
        sp.check_output(
            [sys.executable, "-I", BASE / "linux/workstation-agent", "hooks", client],
            timeout=10,
        )
    )
    obj = json.loads(old, object_pairs_hook=unique) if old is not None else fragment
    if not isinstance(obj, dict) or (client == "copilot" and obj.get("version") != 1):
        raise ValueError("Unknown hook format. See SHUTDOWN.md")
    events = obj.setdefault("hooks", {})
    if not isinstance(events, dict):
        raise TypeError("Unexpected hooks. See SHUTDOWN.md")
    changed = False
    for event, expected in fragment["hooks"].items():
        entries = events.setdefault(event, [])
        if not isinstance(entries, list):
            raise TypeError(f"Unexpected {event} hooks")
        if expected[0] in entries:
            continue
        if "workstation-agent" in json.dumps(entries):
            raise ValueError(f"Conflicting {event} hook. See SHUTDOWN.md")
        entries.extend(expected)
        changed = True
    if old is not None and not changed:
        return old
    return (json.dumps(obj, indent=2) + "\n").encode()


def group(name, files):
    pending = []
    try:
        for path, source, mode in files:
            before = read(path)
            old, perm = before
            new = source(old) if callable(source) else ASSETS[source]
            if new == old:
                if mode == 0o700 and not perm & 0o100:
                    raise ValueError(f"Missing execute permission — {path}")
                continue
            if old is not None and not callable(source):
                raise ValueError(f"Different file already exists — {path}")
            pending.append((path, before, (new, perm or mode)))
    except ERRORS as exc:
        note(f"Skipped {name} at {path} — {exc}")
        return
    if pending:
        PLAN[name] = pending
    else:
        READY.add(name)
        print("  Already set up —", name)


def test(command, **kwargs):
    result = sp.run(command, capture_output=True, check=False, timeout=60, **kwargs)
    if result.returncode:
        raise ValueError(
            f"{Path(command[0]).name} exited with code {result.returncode}"
        )
    return result.stdout


def sample(command, interactive=False):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "R").mkdir()
        (root / "R/check.R").write_bytes(ASSETS["sample/R/check.R"])
        env = dict(
            os.environ,
            HOME=tmp,
            XDG_CONFIG_HOME=tmp,
            XDG_CACHE_HOME=tmp,
            R_PROFILE_USER="/dev/null",
            R_ENVIRON_USER="/dev/null",
            R_HISTFILE="/dev/null",
            PYTHONNOUSERSITE="1",
        )
        script = b'source("R/check.R")\nq("no")\n' if interactive else b""
        out = test(command, cwd=root, env=env, input=script)
        if b"PASS  Mean = 2.5" not in out:
            raise ValueError("The R sample did not pass")
        return out


def checks():
    for name, expected in HASHES.items():
        path = BASE / name
        data = path.read_bytes() if path.is_file() and not path.is_symlink() else None
        if data is None or digest(data) != expected:
            raise ValueError(
                f"Missing or changed {name}. Keep this guide beside the original README.md."
            )
        ASSETS[name] = data
    print("  Bundle verified. Running the six simulated agent tests…", flush=True)
    try:
        test([sys.executable, "-I", BASE / "linux/test-holds.py"], cwd=BASE)
    except ERRORS:
        note(
            "Skipped agent setup. Diagnose with /usr/bin/python3 -I linux/test-holds.py -v"
        )
    else:
        print("  Passed all six tests. No real shutdown hold was requested.")
        files = [
            (BIN / n, "linux/" + n, 0o700) for n in ("workstation-agent", "hold-job.sh")
        ]
        for client, suffix in (
            ("codex", "hooks.json"),
            ("copilot", "hooks/workstation-hold.json"),
        ):
            root = Path(os.getenv(client.upper() + "_HOME") or HOME / ("." + client))
            files.append((root / suffix, lambda old, c=client: hooks(old, c), 0o600))
            if not shutil.which(client):
                note(
                    f"{client} is missing from PATH. The hooks can be prepared now but require the CLI."
                )
        group("Agent helpers and hooks for Codex and Copilot", files)
    r, rs = shutil.which("R"), shutil.which("Rscript")
    if not r or not rs:
        note("R or Rscript missing. On Arch install the r package, then rerun.")
        return None, None
    try:
        out = sample([rs, "--vanilla", "R/check.R"])
        if b"R home: " + test([r, "RHOME"]).strip() not in out:
            raise ValueError("R and Rscript may be from different installations")
        print("  R passed — mean 2.5 and a temporary PDF.", r, rs)
        return r, rs
    except ERRORS as exc:
        note(f"R check failed — {exc}. Try (cd sample && Rscript --vanilla R/check.R)")
        return None, None


def get_radian(r, check):
    private = DATA / "workstation-guide/radian-venv"
    candidates = [
        DATA / "codex-arch-kit/venv/bin/radian",
        private / "bin/radian",
        shutil.which("radian"),
        BIN / "radian",
    ]
    radian = next(
        (
            str(p)
            for p in candidates
            if p and Path(p).is_file() and os.access(p, os.X_OK)
        ),
        None,
    )
    if not radian:
        if check:
            raise ValueError(
                "radian missing. Interactive mode can install it privately."
            )
        safe(private)
        if private.exists():
            raise ValueError(f"Check the incomplete environment at {private}")
        print("  Optional download into a new private environment at", private)
        if not ask("Install radian 0.8.0 and its dependencies from PyPI now?"):
            raise ValueError("radian installation skipped")
        private.mkdir(parents=True, exist_ok=False)
        sp.run([sys.executable, "-I", "-m", "venv", private], check=True)
        sp.run(
            [
                private / "bin/python",
                "-I",
                "-m",
                "pip",
                "--isolated",
                "--disable-pip-version-check",
                "install",
                "--no-input",
                "radian==0.8.0",
            ],
            check=True,
        )
        radian = str(private / "bin/radian")
    sample([radian, "--r-binary=" + r, "--no-save", "--no-restore", "--vanilla"], True)
    print("  radian passed the same R test —", radian)
    return radian


def vscode(r, check):
    variants = [
        ("Code", "code", ".vscode"),
        ("Code - OSS", "code-oss", ".vscode-oss"),
        ("Code - Insiders", "code-insiders", ".vscode-insiders"),
        ("VSCodium", "codium", ".vscode-oss"),
    ]
    choices = [v for v in variants if (CONFIG / v[0] / "User").is_dir()]
    if not choices:
        raise ValueError("Open VS Code once, close it and rerun this guide")
    choice = choices[0]
    if len(choices) > 1:
        if check:
            raise ValueError("Several editions found. Choose one in interactive mode.")
        print("  Choose a VS Code edition")
        for i, v in enumerate(choices, 1):
            print(" ", i, v[0])
        value = input("Number or Enter to skip: ").strip()
        if value not in [str(i + 1) for i in range(len(choices))]:
            raise ValueError("No edition selected")
        choice = choices[int(value) - 1]
    product, cli, dot = choice
    target = CONFIG / product / "User/settings.json"
    old = read(target)[0]
    settings(old, {})  # diagnose ambiguous input before offering downloads

    def manifests():
        return sorted(
            (HOME / dot / "extensions").glob("reditorsupport.r-*/package.json"),
            key=lambda p: tuple(map(int, re.findall(r"\d+", p.parent.name))),
            reverse=True,
        )

    found = manifests()
    if (
        not found
        and product in ("Code", "Code - Insiders")
        and shutil.which(cli)
        and not check
    ) and ask(f"Download and install the REditorSupport.r extension in {product} now?"):
        sp.run([cli, "--install-extension", "REditorSupport.r"], check=True, cwd=HOME)
        found = manifests()
    if not found:
        raise ValueError(
            f"Install REditorSupport.r in {product} and rerun. See EDITORS.md for custom directories."
        )
    config = json.loads(found[0].read_bytes())["contributes"]["configuration"]
    props = {
        k
        for section in (config if isinstance(config, list) else [config])
        for k in section.get("properties", {})
    }
    for name in ("radian", "radian-legacy"):
        desired = json.loads(ASSETS["vscode/" + name + ".json"])
        if set(desired) - {"[r]"} <= props:
            break
    else:
        raise ValueError("Unrecognized R extension version. See EDITORS.md")
    radian = get_radian(r, check)
    modern = name == "radian"
    desired["r.executablePath" if modern else "r.rpath.linux"] = r
    desired["r.consolePath" if modern else "r.rterm.linux"] = radian
    desired["r.consoleArgs" if modern else "r.rterm.option"][0] = "--r-binary=" + r
    group(
        product + " — native R and radian",
        [(target, lambda existing: settings(existing, desired), 0o600)],
    )
    print(
        "  R settings in scope —", ", ".join(desired), "(keep existing [r] formatting)"
    )


def editors(r, rs, check):
    nvim = CONFIG / (os.getenv("NVIM_APPNAME") or "nvim")
    if shutil.which("nvim") or nvim.is_dir():
        lua = "after/plugin/project-tools.lua"
        group(
            "Neovim / NvChad — R and interactive agent commands",
            [(nvim / lua, "nvim/" + lua, 0o600)],
        )
    else:
        note("Neovim not found. Install neovim and rerun if wanted.")
    if not r:
        note("Fix R first for VS Code, Geany and IntelliJ IDEA.")
        return
    try:
        vscode(r, check)
    except (*ERRORS, KeyError, AttributeError) as exc:
        note(f"Skipped VS Code — {exc}")
    if rs != "/usr/bin/Rscript" and not (
        Path("/usr/bin/Rscript").is_file() and Path(rs).samefile("/usr/bin/Rscript")
    ):
        note(
            "Geany and IDEA templates expect /usr/bin/Rscript. See EDITORS.md for your custom path."
        )
        return
    geany = "geany/filedefs/filetypes.r"
    if shutil.which("geany") or (CONFIG / "geany").is_dir():
        group("Geany — run saved R files", [(CONFIG / geany, geany, 0o600)])
    else:
        note("Geany not found. Open it once and rerun if wanted.")
    ideas = sorted(
        p
        for p in (CONFIG / "JetBrains").glob("*")
        if p.is_dir() and p.name.startswith(("IntelliJIdea", "IdeaIC"))
    )
    if not ideas:
        note(
            "No IntelliJ IDEA profile found. Open IDEA once and rerun, or use EDITORS.md."
        )
    for profile in ideas:
        dest = profile / "tools/Project-R.xml"
        group(
            profile.name + " — Run saved R file", [(dest, "idea/Project-R.xml", 0o600)]
        )


def finish():
    print("\nNext steps for configured tools")
    for item in sorted(READY):
        if item.startswith("Agent "):
            if shutil.which("systemd-inhibit") and ask(
                "Check a real shutdown hold briefly using /usr/bin/true? No reboot or shutdown"
            ):
                try:
                    test([BIN / "hold-job.sh", "check", "--", "/usr/bin/true"])
                    print("  The system granted the test hold and the test finished.")
                except ERRORS:
                    note(
                        "Hold test failed. Check logind permissions before relying on protection."
                    )
            print(
                "  In a project, start ~/.local/bin/workstation-agent codex and review /hooks."
            )
            print(
                "  For Copilot use ~/.local/bin/workstation-agent copilot and check /env."
            )
            print(
                "  Only trust the expected hooks. Plain CLI launches are outside the wrapper."
            )
            print(
                "  During work, check systemd-inhibit --list in a second terminal. See SHUTDOWN.md."
            )
        elif item.startswith("Neovim"):
            print(
                "  Restart Neovim. Try :ProjectRFile, :ProjectR, :ProjectCodex or :ProjectCopilot."
            )
        elif "radian" in item:
            print('  In VS Code use R: Create R terminal and run source("R/check.R").')
        elif item.startswith("Geany"):
            print(
                "  Set the Geany project base to sample and press F5 on a trusted R/check.R."
            )
        else:
            print(
                "  Restart",
                item.split()[0],
                "and use Tools → Project R → Run saved R file.",
            )
    if any(not item.startswith("Agent ") for item in READY):
        print(
            "  Open", BASE / "sample", "as the project with R/check.R. Expect mean 2.5."
        )
    if NOTES:
        print(
            "See the • notes above for anything skipped or missing. Rerun after fixing it."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Offline preview only")
    parser.add_argument(
        "--undo", metavar="BACKUP", help="Restore unchanged files from one run"
    )
    args = parser.parse_args()
    if (
        os.geteuid() == 0
        or not sys.platform.startswith("linux")
        or sys.version_info < (3, 10)
    ):
        raise ValueError(
            "Use Linux and Python 3.10+ as your normal user, without sudo."
        )
    os.umask(0o077)
    check = args.check or not sys.stdin.isatty()
    if args.undo:
        undo(args.undo, check)
        return
    print("Workstation guide •", BASE)
    print(
        "Preview only."
        if check
        else "Enter skips a question. Save work and close editors before applying."
    )
    print("1. Check the original bundle, agent helpers and R")
    r, rs = checks()
    print("\n2. Check editors and radian")
    if not check:
        print(
            "  Optional downloads happen only on a separate yes. File undo excludes downloads."
        )
    editors(r, rs, check)
    print("\n3. Review configuration files")
    for i, (name, files) in enumerate(PLAN.items(), 1):
        print(i, name)
        for path, (old, _), _ in files:
            print("    Create" if old is None else "    Back up and merge", path)
    if not PLAN:
        print("No pending file changes.")
    if check:
        print("Preview finished. No settings changed.")
        return
    if PLAN:
        print(
            "Existing helpers and editor templates are never replaced. Hook entries are added once."
        )
        response = (
            input(
                "Type yes for all listed groups, numbers separated by spaces to choose, or Enter to skip: "
            )
            .strip()
            .lower()
        )
        choices = list(PLAN)
        if response not in ("yes", "y"):
            parts = response.split()
            valid = [str(n + 1) for n in range(len(choices))]
            if not parts or not set(parts) <= set(valid):
                print("No configuration files changed.")
                return
            choices = [name for n, name in enumerate(choices, 1) if str(n) in parts]
        apply([item for name in choices for item in PLAN[name]])
        READY.update(choices)
    finish()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nStopped.")
    except ERRORS as error:
        sys.exit(f"Stopped — {error}")
