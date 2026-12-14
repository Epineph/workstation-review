#!/usr/bin/env python3
"""Back up explicit files under HOME and restore them with a safety snapshot."""

import argparse
import hashlib
import json
import os
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

STATE_DIR = Path(".local/state/workstation-config-backups")


@dataclass(frozen=True)
class FileState:
    data: bytes | None
    mode: int | None

    @property
    def digest(self) -> str | None:
        return hashlib.sha256(self.data).hexdigest() if self.data is not None else None


def checked_path(root: Path, relative: Path) -> Path:
    if relative.is_absolute() or not relative.parts or ".." in relative.parts:
        raise ValueError(f"expected a relative path inside {root}: {relative}")
    path = root
    for part in relative.parts:
        path /= part
        if path.is_symlink():
            raise ValueError(f"refusing symbolic link: {path}")
    return path


def config_name(name: str) -> Path:
    path = Path(name)
    if (
        str(path) != name
        or path.is_absolute()
        or not path.parts
        or ".." in path.parts
        or path == STATE_DIR
        or STATE_DIR in path.parents
    ):
        raise ValueError(f"not a configuration path: {name}")
    return path


def file_version(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def read_file(root: Path, relative: Path) -> FileState:
    path = checked_path(root, relative)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return FileState(None, None)
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"not a regular file: {path}")

    ver = file_version(info)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if file_version(os.fstat(stream.fileno())) != ver:
            raise ValueError(f"file changed while opening: {path}")
        data = stream.read()
        if file_version(os.fstat(stream.fileno())) != ver:
            raise ValueError(f"file changed while reading: {path}")
    if file_version(path.lstat()) != ver:
        raise ValueError(f"file changed while reading: {path}")
    return FileState(data, stat.S_IMODE(info.st_mode))


def require_private_directory(path: Path) -> None:
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
    ):
        raise ValueError(f"snapshot directory must be private and owned by you: {path}")


def capture(home: Path, names: list[Path]) -> dict[Path, FileState]:
    if len(set(names)) != len(names):
        raise ValueError("the configuration path list contains duplicates")
    return {name: read_file(home, name) for name in names}


def write_snapshot(
    base: Path, states: dict[Path, FileState], *, prefix: str = "snapshot-"
) -> Path:
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    require_private_directory(base)
    directory = Path(tempfile.mkdtemp(prefix=prefix, dir=base))
    entries = []
    for name, state in states.items():
        if state.data is not None:
            contents = directory / "files" / name
            contents.parent.mkdir(parents=True, exist_ok=True)
            contents.write_bytes(state.data)
        entries.append({"path": str(name), "mode": state.mode, "sha256": state.digest})
    manifest = directory / "manifest.json"
    manifest.write_text(
        json.dumps({"version": 1, "files": entries}, indent=2) + "\n",
        encoding="utf-8",
    )
    if read_snapshot(base, directory) != states:
        raise ValueError(f"snapshot verification failed: {directory}")
    return directory


def read_snapshot(base: Path, directory: Path) -> dict[Path, FileState]:
    if directory.parent != base:
        raise ValueError(f"snapshot must be a direct child of {base}: {directory}")
    require_private_directory(base)
    require_private_directory(directory)
    manifest = read_file(directory, Path("manifest.json")).data
    if manifest is None:
        raise ValueError(f"snapshot has no manifest: {directory}")
    payload = json.loads(manifest)
    if (
        not isinstance(payload, dict)
        or payload.get("version") != 1
        or not isinstance(payload.get("files"), list)
        or not payload["files"]
    ):
        raise ValueError(f"invalid snapshot manifest: {directory}")
    states = {}
    for entry in payload["files"]:
        if (
            not isinstance(entry, dict)
            or entry.keys() != {"path", "mode", "sha256"}
            or not isinstance(entry["path"], str)
        ):
            raise ValueError(f"invalid manifest entry: {directory}")
        name = config_name(entry["path"])
        mode = entry["mode"]
        if name in states or (
            mode is not None and (type(mode) is not int or not 0 <= mode <= 0o777)
        ):
            raise ValueError(f"invalid or duplicate manifest entry: {name}")
        stored = read_file(directory, Path("files") / name)
        if stored.digest != entry["sha256"] or (mode is None) != (stored.data is None):
            raise ValueError(f"backup does not match manifest: {name}")
        states[name] = FileState(stored.data, mode)
    return states


def restore_file(home: Path, name: Path, saved: FileState, current: FileState) -> None:
    if read_file(home, name) != current:
        raise ValueError(f"file changed since the pre-restore snapshot: {name}")
    if saved == current:
        return
    target = checked_path(home, name)
    if saved.data is None:
        target.unlink()
        return

    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".config-restore-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(saved.data)
            assert saved.mode is not None
            os.fchmod(stream.fileno(), saved.mode)
        if read_file(home, name) != current:
            raise ValueError(f"file changed before replacement: {name}")
        os.replace(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Snapshot the listed paths")
    backup.add_argument("paths", nargs="+", help="File paths relative to HOME")
    restore = commands.add_parser("restore", help="Preview or restore a snapshot")
    restore.add_argument("snapshot", type=Path, help="Path printed by backup")
    restore.add_argument("--apply", action="store_true", help="Perform the restore")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        home = Path.home().resolve(strict=True)
        base = checked_path(home, STATE_DIR)
        if args.command == "backup":
            states = capture(home, [config_name(name) for name in args.paths])
            print(write_snapshot(base, states))
        else:
            saved = read_snapshot(base, args.snapshot.expanduser().absolute())
            current = capture(home, list(saved))
            if not args.apply:
                for name, state in saved.items():
                    if state != current[name]:
                        action = "Remove" if state.data is None else "Restore"
                        print(f"{action} {home / name}")
                print("Preview only; use --apply to make changes.")
                return 0
            safety = write_snapshot(base, current, prefix="before-restore-")
            print(f"Pre-restore snapshot: {safety}", flush=True)
            for name, state in saved.items():
                restore_file(home, name, state, current[name])
            if capture(home, list(saved)) != saved:
                raise ValueError("restored files did not match the snapshot")
            print("Restore complete.")
    except (OSError, ValueError) as error:
        print(f"config-snapshot: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
