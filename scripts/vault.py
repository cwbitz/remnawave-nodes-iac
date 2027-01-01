#!/usr/bin/env python3
"""Ansible Vault read/write helpers and CLI, through the vault API.

`view` and `encrypt` back the Makefile's vault targets; `edit_vault.py` and
`prune_rebuild_secrets.py` import the same helpers, so every control-node vault
operation goes through ansible.parsing.vault instead of the ansible-vault CLI.

The CLI entry point imports ansible.cli, which imports the SSH agent helper and
therefore the deprecated cryptography DSA module. The vault API does not load the
SSH agent, so these operations stay clean without suppressing warnings.

The vault password file is read from ANSIBLE_VAULT_PASSWORD_FILE (every
consumer's Makefile exports it).
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from ansible.parsing.vault import VaultLib, VaultSecret

VAULT_MARKER = b"$ANSIBLE_VAULT"


def password_file() -> Path:
    value = os.environ.get("ANSIBLE_VAULT_PASSWORD_FILE")
    if not value:
        raise SystemExit("ERROR: ANSIBLE_VAULT_PASSWORD_FILE is not set")
    path = Path(value)
    if not path.exists():
        raise SystemExit(f"ERROR: vault password file not found: {path}")
    return path


def load_lib() -> VaultLib:
    secret = VaultSecret(password_file().read_text(encoding="utf-8").strip().encode())
    return VaultLib([("default", secret)])


def is_encrypted(data: bytes) -> bool:
    return VAULT_MARKER in data[:4096]


def decrypt(blob: bytes, vault: VaultLib | None = None) -> bytes:
    return (vault or load_lib()).decrypt(blob)


def encrypt(plaintext: bytes, vault: VaultLib | None = None) -> bytes:
    return (vault or load_lib()).encrypt(plaintext)


def read_plaintext(path: str | Path, vault: VaultLib | None = None) -> bytes:
    data = Path(path).read_bytes()
    if not is_encrypted(data):
        return data
    return decrypt(data, vault)


def write_encrypted(
    path: str | Path,
    plaintext: bytes,
    vault: VaultLib | None = None,
    mode: int | None = None,
) -> None:
    target = Path(path).resolve()
    vault = vault or load_lib()
    encrypted = vault.encrypt(plaintext)
    if vault.decrypt(encrypted) != plaintext:
        raise ValueError("the encrypted result did not decrypt back to the plaintext")
    if mode is None:
        mode = target.stat().st_mode & 0o777 if target.exists() else 0o600
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(encrypted)
        os.chmod(temporary, mode)
        os.replace(temporary, target)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def view(path: Path) -> int:
    try:
        sys.stdout.write(read_plaintext(path).decode("utf-8"))
    except Exception as error:  # noqa: BLE001 - the CLI must show a clean error
        print(f"ERROR: could not decrypt {path}: {error}", file=sys.stderr)
        return 1
    return 0


def encrypt_file(path: Path) -> int:
    try:
        data = path.read_bytes()
        if is_encrypted(data):
            raise ValueError("the file is already encrypted")
        write_encrypted(path, data, mode=0o600)
    except Exception as error:  # noqa: BLE001
        print(f"ERROR: could not encrypt {path}: {error}", file=sys.stderr)
        return 1
    return 0


def write_file(path: Path, plaintext_path: Path) -> int:
    try:
        write_encrypted(path, Path(plaintext_path).read_bytes(), mode=0o600)
    except Exception as error:  # noqa: BLE001
        print(f"ERROR: could not write {path}: {error}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["view", "encrypt", "write"])
    parser.add_argument("vault", type=Path)
    parser.add_argument("plaintext", type=Path, nargs="?")
    args = parser.parse_args()
    if args.command == "view":
        return view(args.vault)
    if args.command == "encrypt":
        return encrypt_file(args.vault)
    if args.plaintext is None:
        parser.error("write requires a plaintext file")
    return write_file(args.vault, args.plaintext)


if __name__ == "__main__":
    raise SystemExit(main())
