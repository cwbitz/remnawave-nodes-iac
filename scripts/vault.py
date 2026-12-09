#!/usr/bin/env python3
"""Ansible Vault operations through the vault API, not the ansible-vault CLI.

The CLI entry point imports ansible.cli, which imports the SSH agent helper and
therefore the deprecated cryptography DSA module. The vault API in
ansible.parsing.vault does not load the SSH agent, so these operations stay
clean without suppressing warnings.

The vault password file is read from ANSIBLE_VAULT_PASSWORD_FILE (every
consumer's Makefile exports it).
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from ansible.parsing.vault import VaultLib, VaultSecret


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


def decrypt_file(path: Path, vault: VaultLib | None = None) -> bytes:
    vault = vault or load_lib()
    return vault.decrypt(path.read_bytes())


def write_encrypted(path: Path, plaintext: bytes, vault: VaultLib | None = None) -> None:
    vault = vault or load_lib()
    path.write_bytes(vault.encrypt(plaintext))
    path.chmod(0o600)


def encrypt_in_place(path: Path) -> None:
    write_encrypted(path, path.read_bytes())


def view(path: Path) -> int:
    try:
        sys.stdout.write(decrypt_file(path).decode("utf-8"))
    except Exception as error:  # noqa: BLE001 - the CLI must show a clean error
        print(f"ERROR: could not decrypt {path}: {error}", file=sys.stderr)
        return 1
    return 0


def edit(path: Path) -> int:
    try:
        vault = load_lib()
        plaintext = decrypt_file(path, vault)
    except Exception as error:  # noqa: BLE001
        print(f"ERROR: could not decrypt {path}: {error}", file=sys.stderr)
        return 1
    editor = os.environ.get("EDITOR") or os.environ.get("VISUAL") or "vi"
    with tempfile.NamedTemporaryFile("wb", delete=False) as handle:
        handle.write(plaintext)
        temporary = Path(handle.name)
    try:
        temporary.chmod(0o600)
        subprocess.run([*shlex.split(editor), str(temporary)], check=True)
        updated = temporary.read_bytes()
        if updated == plaintext:
            print(f"vault unchanged: {path}", file=sys.stderr)
            return 0
        write_encrypted(path, updated, vault)
        print(f"vault updated: {path}", file=sys.stderr)
        return 0
    except subprocess.CalledProcessError as error:
        print(f"ERROR: the editor exited with status {error.returncode}", file=sys.stderr)
        return error.returncode
    except Exception as error:  # noqa: BLE001
        print(f"ERROR: could not write {path}: {error}", file=sys.stderr)
        return 1
    finally:
        temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["view", "edit", "encrypt"])
    parser.add_argument("vault", type=Path)
    args = parser.parse_args()
    if args.command == "view":
        return view(args.vault)
    if args.command == "encrypt":
        try:
            encrypt_in_place(args.vault)
        except Exception as error:  # noqa: BLE001
            print(f"ERROR: could not encrypt {args.vault}: {error}", file=sys.stderr)
            return 1
        return 0
    return edit(args.vault)


if __name__ == "__main__":
    raise SystemExit(main())
