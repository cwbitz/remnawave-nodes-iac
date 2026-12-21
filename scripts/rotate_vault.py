#!/usr/bin/env python3
"""Remove declared project-generated keys from an encrypted host vault.

Used by `make rotate` before the project's normal deploy/bootstrap step
regenerates the selected values. The encrypted vault is backed up first and
the rewritten vault is verified by decrypting it back. Values are never
printed.

Usage:
  rotate_vault.py <vault.yml> --allowed "key1 key2" [--keys "key1 key2"]
                  [--backup-dir DIR] [--dry-run]
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sort_vault_keys import line_bag, split_blocks  # noqa: E402

VAULT_MARKER = b"$ANSIBLE_VAULT"


def split_keys(value: str) -> list[str]:
    return [item for item in value.replace(",", " ").split() if item]


def backup(path: Path, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = backup_dir / f"vault-{stamp}.yml"
    suffix = 1
    while target.exists():
        target = backup_dir / f"vault-{stamp}-{suffix}.yml"
        suffix += 1
    shutil.copyfile(path, target)
    os.chmod(target, 0o600)
    return target


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("vault", help="encrypted host vault")
    parser.add_argument("--allowed", required=True, help="space/comma separated allowed generated keys")
    parser.add_argument("--keys", default="", help="keys to rotate (default: all allowed)")
    parser.add_argument("--backup-dir", required=True, help="directory for the encrypted vault backup")
    parser.add_argument("--dry-run", action="store_true", help="report what would be removed")
    args = parser.parse_args(argv)

    allowed = split_keys(args.allowed)
    requested = split_keys(args.keys) or allowed
    unknown = [key for key in requested if key not in allowed]
    if unknown:
        print("unsupported rotate key(s): " + ", ".join(unknown), file=sys.stderr)
        print("allowed generated keys: " + ", ".join(allowed), file=sys.stderr)
        return 2
    if not requested:
        print("no project-generated keys declared", file=sys.stderr)
        return 2

    path = Path(args.vault)
    if not path.is_file():
        print(f"no vault at {path}; nothing to rotate", file=sys.stderr)
        return 1
    if VAULT_MARKER not in path.read_bytes()[:4096]:
        print(f"{path} is not an encrypted vault", file=sys.stderr)
        return 1

    vault_bin = os.environ.get("ANSIBLE_VAULT_BIN") or "ansible-vault"
    original = subprocess.run([vault_bin, "view", str(path)], capture_output=True)
    if original.returncode != 0:
        print(f"could not decrypt {path}", file=sys.stderr)
        return original.returncode
    text = original.stdout.decode("utf-8")
    content = text if text.endswith("\n") else text + "\n"
    header, blocks = split_blocks(content)
    present = [key for key in requested if any(key == name for name, _ in blocks)]
    if not present:
        print("nothing to remove from the vault; regenerating/apply will still run")
        return 0
    if args.dry_run:
        print("would rotate: " + ", ".join(present))
        return 0

    kept = [(name, block) for name, block in blocks if name not in present]
    rewritten = "".join(header + [line for _, block in sorted(kept, key=lambda item: item[0]) for line in block])
    removed = "".join(line for name, block in blocks if name in present for line in block)
    if sorted(line_bag(rewritten) + line_bag(removed)) != line_bag(content):
        print("refusing to rewrite the vault: text does not round-trip", file=sys.stderr)
        return 1

    backup_path = backup(path, Path(args.backup_dir))
    with tempfile.TemporaryDirectory(dir=str(path.parent), prefix=".rotate-") as tmp:
        plain = Path(tmp) / "plain.yml"
        encrypted = Path(tmp) / "vault.yml"
        plain.write_text(rewritten, encoding="utf-8")
        result = subprocess.run(
            [vault_bin, "encrypt", "--output", str(encrypted), str(plain)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"encryption failed: {result.stderr.strip()}", file=sys.stderr)
            return result.returncode
        check = subprocess.run([vault_bin, "view", str(encrypted)], capture_output=True)
        if check.returncode != 0 or check.stdout.decode("utf-8") != rewritten:
            print("refusing to write the vault: encrypted result did not round-trip", file=sys.stderr)
            return 1
        os.chmod(encrypted, path.stat().st_mode & 0o777)
        os.replace(encrypted, path)
    print("rotating vault keys: " + ", ".join(present))
    print(f"backup: {backup_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
