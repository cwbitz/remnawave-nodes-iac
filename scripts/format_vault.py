#!/usr/bin/env python3
"""Rewrite a plaintext vault into the three labelled sections from the template.

The template (inventory/host_vars/example/vault.yml.example) is the single source
of truth for both the section headers and which key belongs to which section. The
input vault may be flat or already sectioned; every top-level key block is kept
verbatim (line for line, in order within its section) and sorted A-Z inside its
section. Section headers are copied from the template.

Usage: format_vault.py <plaintext-vault.yml> [template-vault.yml]
Exit:  0 formatted, 1 refused/failed, 2 usage.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sort_vault_keys import BANNER_RE, KEY_RE, SECTION_TITLE_RE, split_sections  # noqa: E402

DEFAULT_TEMPLATE = (
    Path(__file__).resolve().parents[1]
    / "inventory"
    / "host_vars"
    / "example"
    / "vault.yml.example"
)
FALLBACK_SECTION = 1


def template_layout(path: Path):
    text = path.read_text(encoding="utf-8")
    sectioned = split_sections(text)
    if sectioned is None:
        raise ValueError(f"{path} has no labelled vault sections")
    _, sections = sectioned
    headers = []
    key_to_section = {}
    for index, (_, header, _, blocks) in enumerate(sections):
        headers.append([line if line.endswith("\n") else line + "\n" for line in header])
        for name, _ in blocks:
            key_to_section[name] = index
    return headers, key_to_section


def is_section_header(line: str) -> bool:
    stripped = line.rstrip("\r\n")
    return bool(BANNER_RE.match(stripped) or SECTION_TITLE_RE.match(stripped))


def extract_blocks(text: str):
    lines = text.splitlines(keepends=True)
    blocks: dict[str, list[str]] = {}
    current: list[str] | None = None
    current_key = ""

    def finish():
        nonlocal current, current_key
        if current is not None:
            while current and is_section_header(current[-1]):
                current.pop()
            if current_key in blocks:
                raise ValueError(f"duplicate top-level key: {current_key}")
            blocks[current_key] = current
        current = None
        current_key = ""

    for line in lines:
        if KEY_RE.match(line):
            finish()
            current = [line]
            current_key = line.split(":", 1)[0]
        elif current is not None:
            current.append(line)
    finish()
    return blocks


def format_text(text: str, template_path: Path) -> str:
    headers, key_to_section = template_layout(template_path)
    blocks = extract_blocks(text)
    if not blocks:
        raise ValueError("no top-level keys found")

    by_section: list[list[str]] = [[] for _ in headers]
    for key in sorted(blocks):
        section = key_to_section.get(key, FALLBACK_SECTION)
        by_section[section].append(key)

    preamble = "---\n" if text.lstrip().startswith("---") else ""
    out = [preamble]
    for header, keys in zip(headers, by_section):
        out.extend(header)
        for key in keys:
            block = blocks[key]
            if not block[-1].endswith("\n"):
                block[-1] = block[-1] + "\n"
            out.extend(block)
    formatted = "".join(out)

    # Prove every input block survived verbatim before writing.
    check = extract_blocks(formatted)
    if check != blocks:
        raise ValueError("formatted vault does not round-trip the key blocks")
    return formatted


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if not 1 <= len(args) <= 2:
        print("usage: format_vault.py <plaintext-vault.yml> [template-vault.yml]", file=sys.stderr)
        return 2
    path = Path(args[0]).resolve()
    template_path = Path(args[1]) if len(args) == 2 else DEFAULT_TEMPLATE
    try:
        before = path.read_text(encoding="utf-8")
        formatted = format_text(before, template_path)
    except (OSError, ValueError) as error:
        print(f"refusing to format {path}: {error}", file=sys.stderr)
        return 1
    if formatted == before:
        return 0
    mode = path.stat().st_mode & 0o777
    handle, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".yml")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(formatted)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main())
