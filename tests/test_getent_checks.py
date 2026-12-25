"""Reject getent_passwd membership checks that treat missing entries as present.

Ansible's getent module with ``fail_key: false`` returns ``{key: null}`` for a
missing key, so ``key in getent_passwd`` is true for nonexistent accounts.
Always inspect ``.get(key) is not none`` instead.
"""
from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
UNSAFE = re.compile(r"\bin\s+\(*[^)\n]{0,200}getent_passwd", re.IGNORECASE)
SKIP = {"collections", ".cache", ".ansible", ".git", ".terraform", ".terragrunt-cache"}


def test_getent_account_checks_inspect_the_value():
    problems = []
    for path in list(ROOT.glob("roles/**/*.yml")) + list(ROOT.glob("playbooks/**/*.yml")) + list(
        ROOT.glob("ansible/**/*.yml")
    ):
        if any(part in SKIP for part in path.parts):
            continue
        if UNSAFE.search(path.read_text(encoding="utf-8")):
            problems.append(str(path.relative_to(ROOT)))
    assert not problems, "unsafe getent_passwd membership checks: " + ", ".join(problems)
