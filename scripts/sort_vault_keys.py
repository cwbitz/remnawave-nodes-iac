#!/usr/bin/env python3
"""Normalise the layout of a plaintext vault file.

A vault file is grouped into three labelled sections (the same layout as
inventory/host_vars/example/vault.yml.example):

  # ==============================================================================
  # 1. Operator Credentials
  # ...
  # ==============================================================================
  # ==============================================================================
  # 2. Service & Integration Credentials
  # ...
  # ==============================================================================
  # ==============================================================================
  # 3. Internal & Recovery Secrets
  # ...
  # ==============================================================================

Top-level key blocks are sorted alphabetically inside each section. A legacy flat
vault (no section headers) is sorted globally so existing callers keep working
until it is formatted with format_vault.py.

Only the top-level key *blocks* move: a block is a top-level `key:` line plus
everything following it (continuation lines, list items, comments), so comments
and values are preserved verbatim. No YAML parser is involved (the control node's
python3 has no PyYAML): the sort is a pure line permutation, and it is verified
by comparing the line multisets before and after - content can never be lost, and
a mismatch leaves the file untouched.

Usage: sort_vault_keys.py <plaintext-vault.yml>
Output: the number of top-level keys (stdout).
Exit:  0 sorted (or already sorted), 1 refused (file untouched).
"""

import os
import re
import sys
import tempfile

KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*:")
SECTION_TITLE_RE = re.compile(
    r"^#\s+([123])\.\s+(Operator Credentials|Service & Integration Credentials|Internal & Recovery Secrets)\s*$"
)
BANNER_RE = re.compile(r"^#\s*=+\s*$")


def split_blocks(text):
    """Return (header_lines, [(key, block_lines), ...])."""
    header = []
    blocks = []
    current = None
    for line in text.splitlines(keepends=True):
        if KEY_RE.match(line):
            current = [line]
            blocks.append((line.split(":", 1)[0], current))
        elif current is None:
            header.append(line)
        else:
            current.append(line)
    return header, blocks


def split_sections(text):
    """Return (preamble_lines, sections) for a sectioned vault, or None.

    Each section is a tuple (title, header_lines, body_header_lines, blocks):
    header_lines is the comment banner around the title; body_header_lines are
    leading comments/blank lines before the first key in that section.
    """
    lines = text.splitlines(keepends=True)
    titles = [i for i, line in enumerate(lines) if SECTION_TITLE_RE.match(line.rstrip("\r\n"))]
    if not titles:
        return None
    starts = []
    for index in titles:
        start = index - 1 if index > 0 and BANNER_RE.match(lines[index - 1].rstrip("\r\n")) else index
        starts.append(start)
    preamble = lines[: starts[0]]
    sections = []
    for position, title_index in enumerate(titles):
        start = starts[position]
        end = title_index + 1
        while end < len(lines) and lines[end].startswith("#") and not KEY_RE.match(lines[end]):
            end += 1
        body_end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        header = lines[start:end]
        title = SECTION_TITLE_RE.match(lines[title_index].rstrip("\r\n")).group(0)[2:].strip()
        body_header, blocks = split_blocks("".join(lines[end:body_end]))
        sections.append((title, header, body_header, blocks))
    return preamble, sections


def render_sections(preamble, sections):
    out = list(preamble)
    for _, header, body_header, blocks in sections:
        out.extend(header)
        out.extend(body_header)
        for _, block in blocks:
            out.extend(block)
    return "".join(out)


def sort_text(text):
    """Return the sorted text, or None when there is nothing to sort."""
    sectioned = split_sections(text)
    if sectioned is not None:
        preamble, sections = sectioned
        if not any(blocks for _, _, _, blocks in sections):
            return None
        ordered = []
        for title, header, body_header, blocks in sections:
            ordered.append((title, header, body_header, sorted(blocks, key=lambda block: block[0])))
        return render_sections(preamble, ordered)
    header, blocks = split_blocks(text)
    if not blocks:
        return None
    ordered_blocks = sorted(blocks, key=lambda block: block[0])
    return "".join(header + [line for _, block in ordered_blocks for line in block])


def remove_key_blocks(text, removed_names):
    """Remove top-level key blocks, keeping section headers and sorting kept keys.

    Returns (rewritten_text, removed_text).
    """
    removed = set(removed_names)
    sectioned = split_sections(text)
    if sectioned is not None:
        preamble, sections = sectioned
        removed_lines = []
        kept_sections = []
        for title, header, body_header, blocks in sections:
            kept_blocks = []
            for name, block in blocks:
                if name in removed:
                    removed_lines.extend(block)
                else:
                    kept_blocks.append((name, block))
            kept_sections.append(
                (title, header, body_header, sorted(kept_blocks, key=lambda block: block[0]))
            )
        return render_sections(preamble, kept_sections), "".join(removed_lines)
    header, blocks = split_blocks(text)
    kept_blocks = []
    removed_lines = []
    for name, block in blocks:
        if name in removed:
            removed_lines.extend(block)
        else:
            kept_blocks.append((name, block))
    rewritten = "".join(
        header + [line for _, block in sorted(kept_blocks, key=lambda block: block[0]) for line in block]
    )
    return rewritten, "".join(removed_lines)


def line_bag(text):
    """Order-insensitive view of the lines, ignoring a final newline."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return sorted(lines)


def refuse(path, reason):
    print(f"refusing to sort {path}: {reason}", file=sys.stderr)
    return 1


def main(argv):
    if len(argv) != 2:
        print("usage: sort_vault_keys.py <plaintext-vault.yml>", file=sys.stderr)
        return 2
    path = argv[1]
    with open(path, encoding="utf-8") as handle:
        before = handle.read()

    content = before if before.endswith("\n") else before + "\n"
    if split_sections(content) is None:
        _, blocks = split_blocks(content)
        if not blocks:
            return refuse(path, "no top-level keys found")
    else:
        _, sections = split_sections(content)
        if not any(blocks for _, _, _, blocks in sections):
            return refuse(path, "no top-level keys found")

    after = sort_text(content)
    if line_bag(before) != line_bag(after):
        return refuse(path, "the sorted text would not round-trip")

    keys = []
    sectioned = split_sections(content)
    if sectioned is not None:
        for _, _, _, blocks in sectioned[1]:
            keys.extend(key for key, _ in blocks)
    else:
        keys.extend(key for key, _ in split_blocks(content)[1])
    print(len(keys))

    if after == before:
        return 0

    target = os.path.realpath(path)
    mode = os.stat(target).st_mode & 0o777
    handle, tmp = tempfile.mkstemp(dir=os.path.dirname(target), suffix=".yml")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(after)
        os.chmod(tmp, mode)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
