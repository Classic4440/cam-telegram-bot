#!/usr/bin/env python3
"""Fail a Render build unless this commit increases the application version."""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

VERSION_FILE = Path("bot/version.py")
VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")
REPOSITORY_URL = "https://github.com/Classic4440/cam-telegram-bot.git"


def read_version(source: str) -> tuple[int, int, int]:
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if isinstance(value, str) and VERSION_PATTERN.fullmatch(value):
                return tuple(int(part) for part in value.split("."))
    raise ValueError("bot/version.py must define __version__ as MAJOR.MINOR.PATCH")


def previous_version_source() -> str:
    """Read the first-parent version; Render checkouts may have no configured remote."""
    result = subprocess.run(
        ["git", "show", "HEAD^:bot/version.py"], capture_output=True, text=True
    )
    if result.returncode == 0:
        return result.stdout

    # Render's build checkout does not guarantee an 'origin' remote. Fetch from
    # the canonical HTTPS repository URL explicitly rather than relying on one.
    fetch = subprocess.run(
        ["git", "fetch", "--no-tags", "--deepen=2", REPOSITORY_URL, "main"],
        capture_output=True,
        text=True,
    )
    if fetch.returncode != 0:
        detail = fetch.stderr.strip() or fetch.stdout.strip()
        raise RuntimeError(f"could not fetch canonical Git history: {detail}")

    result = subprocess.run(
        ["git", "show", "FETCH_HEAD^:bot/version.py"],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout


def main() -> int:
    try:
        current = read_version(VERSION_FILE.read_text(encoding="utf-8"))
        previous = read_version(previous_version_source())
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"VERSION GATE FAILED: cannot verify version history: {exc}", file=sys.stderr)
        return 1

    if current <= previous:
        print(
            "VERSION GATE FAILED: every deployable commit must increase bot/version.py "
            f"(__version__). Previous={'.'.join(map(str, previous))}; "
            f"current={'.'.join(map(str, current))}.",
            file=sys.stderr,
        )
        return 1

    print(f"VERSION GATE PASSED: {'.'.join(map(str, previous))} -> {'.'.join(map(str, current))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
