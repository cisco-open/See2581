#!/usr/bin/env python
# This software is licensed under the Apache License, Version 2.0.

# Software: See2581
# License: Apache License, Version 2.0
# Licensor: Copyright (c) 2026 Cisco Systems, Inc.
# Author: Terry Hoffman at Cisco Systems
#
# See License.md for full license terms.

"""Version update utility for See2581.

This script reads and writes version metadata directly in See2581.py.

Examples:
  python version_update.py --show
  python version_update.py --bump patch
  python version_update.py --bump minor --release Beta
  python version_update.py --set-version 2.0.0 --release Stable
"""

from __future__ import annotations

import argparse
import re
from datetime import datetime
from pathlib import Path


MAIN_FILE = Path(__file__).with_name("See2581.py")
KEYS = ("__version__", "__build__", "__release__", "__author__")
DEFAULTS = {
    "__version__": "1.0.0",
    "__build__": "20260818-001",
    "__release__": "Stable",
    "__author__": "Terry Hoffman at Cisco Systems (terhoffm@cisco.com)",
}
RELEASE_TYPES = {"ALPHA", "BETA", "RC", "STABLE"}


def _load_main_lines() -> list[str]:
    if not MAIN_FILE.exists():
        raise FileNotFoundError(f"Missing required app file: {MAIN_FILE}")
    return MAIN_FILE.read_text(encoding="utf-8").splitlines(keepends=True)


def read_values() -> dict[str, str]:
    values = dict(DEFAULTS)
    lines = _load_main_lines()
    content = "".join(lines)
    for key in KEYS:
        match = re.search(rf'^{re.escape(key)}\s*=\s*["\']([^"\']+)["\']', content, flags=re.MULTILINE)
        if match and match.group(1).strip():
            values[key] = match.group(1).strip()
    return values


def write_values(values: dict[str, str]) -> None:
    lines = _load_main_lines()
    replaced = {k: False for k in KEYS}

    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        for key in KEYS:
            if replaced[key]:
                continue
            if stripped.startswith(f"{key} ="):
                indent = line[: len(line) - len(stripped)]
                newline = "\r\n" if line.endswith("\r\n") else "\n"
                lines[idx] = f'{indent}{key} = "{values[key]}"{newline}'
                replaced[key] = True

    missing = [k for k, done in replaced.items() if not done]
    if missing:
        raise RuntimeError(
            "Could not find metadata assignments in See2581.py for: " + ", ".join(missing)
        )

    MAIN_FILE.write_text("".join(lines), encoding="utf-8")


def parse_version(version: str) -> tuple[int, int, int]:
    parts = [p for p in version.strip().split(".") if p != ""]
    if len(parts) == 2:
        parts.append("0")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError("Version must be in major.minor.patch numeric format")
    return int(parts[0]), int(parts[1]), int(parts[2])


def normalize_release(release: str) -> str:
    cleaned = release.strip()
    upper = cleaned.upper()
    if upper not in RELEASE_TYPES:
        raise ValueError("Release type must be one of: Alpha, Beta, RC, Stable")
    return {
        "ALPHA": "Alpha",
        "BETA": "Beta",
        "RC": "RC",
        "STABLE": "Stable",
    }[upper]


def next_build(current_build: str) -> str:
    today = datetime.now().strftime("%Y%m%d")
    match = re.fullmatch(r"(\d{8})-(\d{3})", current_build.strip())
    if match and match.group(1) == today:
        build_num = int(match.group(2)) + 1
    else:
        build_num = 1
    return f"{today}-{build_num:03d}"


def bump_version(version: str, bump: str) -> str:
    major, minor, patch = parse_version(version)
    if bump == "major":
        major, minor, patch = major + 1, 0, 0
    elif bump == "minor":
        minor, patch = minor + 1, 0
    elif bump == "patch":
        patch += 1
    return f"{major}.{minor}.{patch}"


def print_values(values: dict[str, str]) -> None:
    print(f'__version__ = "{values["__version__"]}"')
    print(f'__build__ = "{values["__build__"]}"')
    print(f'__release__ = "{values["__release__"]}"')
    print(f'__author__ = "{values["__author__"]}"')


def interactive_mode() -> int:
    values = read_values()

    print("See2581 - Version Update Utility")
    print("=" * 50)
    print("Current version metadata:")
    print_values(values)

    print("\nUpdate options:")
    print("1. Patch release (x.x.N + increment build)")
    print("2. Minor release (x.N.0 + increment build)")
    print("3. Major release (N.0.0 + increment build)")
    print("4. Change release type only (+ increment build)")
    print("5. Just increment build number")
    print("q. Quit without changes")

    choice = input("\nSelect option (1-5, q): ").strip().lower()
    updated = dict(values)

    try:
        if choice == "q":
            print("No changes made. Exiting.")
            return 0
        if choice == "1":
            updated["__version__"] = bump_version(values["__version__"], "patch")
        elif choice == "2":
            updated["__version__"] = bump_version(values["__version__"], "minor")
        elif choice == "3":
            updated["__version__"] = bump_version(values["__version__"], "major")
        elif choice == "4":
            release = input("New release type (Alpha/Beta/RC/Stable): ")
            updated["__release__"] = normalize_release(release)
        elif choice == "5":
            pass
        else:
            print("Invalid choice. No changes made.")
            return 1

        updated["__build__"] = next_build(values["__build__"])
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    write_values(updated)
    print("\nUpdated version metadata:")
    print_values(updated)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Update See2581 version/build/release metadata")
    parser.add_argument("--show", action="store_true", help="Show current version metadata")
    parser.add_argument("--bump", choices=["major", "minor", "patch", "build"], help="Bump version/build")
    parser.add_argument("--set-version", help="Set exact version (major.minor.patch)")
    parser.add_argument("--release", help="Set release type (Alpha/Beta/RC/Stable)")
    args = parser.parse_args()

    if not any([args.show, args.bump, args.set_version, args.release]):
        return interactive_mode()

    values = read_values()
    updated = dict(values)

    try:
        if args.set_version:
            major, minor, patch = parse_version(args.set_version)
            updated["__version__"] = f"{major}.{minor}.{patch}"

        if args.bump and args.bump in {"major", "minor", "patch"}:
            updated["__version__"] = bump_version(updated["__version__"], args.bump)

        if args.release:
            updated["__release__"] = normalize_release(args.release)

        if args.bump or args.set_version or args.release:
            updated["__build__"] = next_build(values["__build__"])
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1

    if updated != values:
        write_values(updated)

    if args.show or updated == values:
        print_values(updated)
    else:
        print("Updated version metadata:")
        print_values(updated)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
