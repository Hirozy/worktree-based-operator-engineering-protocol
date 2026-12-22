"""Maintain shared file-search rules in a verified project worktrees directory."""

import argparse
import fcntl
import os
from pathlib import Path
import stat
import sys


RULES = (b"!/*/.agent-artifacts/", b"!/*/.agent-artifacts/**")


def ensure_worktree_ignore(root):
    if not root.is_absolute() or root.name != "worktrees":
        raise ValueError("Expected the project's absolute worktrees directory")
    real = root.resolve(strict=True)
    if ".git" in real.parts or any(os.path.lexists(path / ".git") for path in (real, *real.parents)):
        raise ValueError("The shared .ignore must be outside Git checkouts and Git metadata")

    # Pin the parent and refuse redirection of either the directory or the file.
    parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        flags = os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK
        try:
            descriptor = os.open(".ignore", flags | os.O_CREAT | os.O_EXCL, 0o666, dir_fd=parent)
        except FileExistsError:
            descriptor = os.open(".ignore", flags, dir_fd=parent)
    finally:
        os.close(parent)

    with os.fdopen(descriptor, "a+b") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Expected a regular .ignore file without additional hard links")
        # Concurrent Coordinators must check for missing lines under the same lock.
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        original = stream.read()
        lines = original.splitlines()
        missing = [rule for rule in RULES if rule not in lines]
        if not missing:
            return False
        newline = b"\r\n" if b"\r\n" in original else b"\n"
        separator = newline if original and not original.endswith(b"\n") else b""
        stream.write(separator + newline.join(missing) + newline)
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worktrees_root", type=Path)
    args = parser.parse_args()
    try:
        changed = ensure_worktree_ignore(args.worktrees_root)
    except (OSError, ValueError) as error:
        print(f"Cannot configure {args.worktrees_root / '.ignore'}: {error}", file=sys.stderr)
        return 1
    print("updated" if changed else "unchanged")
    return 0


if __name__ == "__main__":
    sys.exit(main())
