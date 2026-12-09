#!/usr/bin/env python3
"""Edit an encrypted vault file without losing secrets written meanwhile.

A vault edit must not overwrite a generated secret that a deploy writes while
the editor is open. This tool fingerprints the encrypted file before the edit,
decrypts it into a private temp file, and refuses the write when the file changed
in the meantime (keeping the edited text for a manual merge instead).

A successful save sorts the top-level keys alphabetically
(`sort_vault_keys.py` semantics), verifies the sorted text line by line,
encrypts into a sibling temp file, decrypts that file back to prove it
round-trips, and only then replaces the vault atomically. Encryption goes
through `vault.py` and the Ansible vault API, not the ansible-vault CLI.

Run it with the ansible-core interpreter (the Makefile passes `$(VAULT_PYTHON)`):
`vault.py` imports ansible at load time.

Usage: edit_vault.py <vault.yml> [--editor CMD]
Exit:  0 written (or no change), 1 refused/aborted, 2 usage, editor rc otherwise.
"""

import hashlib
import os
import shlex
import subprocess
import sys
import tempfile
from argparse import ArgumentParser
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sort_vault_keys import line_bag, sort_text, split_blocks  # noqa: E402
from vault import VAULT_MARKER, load_lib, read_plaintext, write_encrypted  # noqa: E402


def fingerprint(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def editor_command(explicit):
    for candidate in (explicit, os.environ.get("EDITOR"), os.environ.get("VISUAL")):
        if candidate:
            return shlex.split(candidate)
    return ["vi"]


def refuse(message, keep=None):
    print(f"refusing to write the vault: {message}", file=sys.stderr)
    if keep:
        print(f"the edited text is kept at {keep}", file=sys.stderr)
    return 1


def main(argv=None):
    parser = ArgumentParser(description=__doc__, add_help=True)
    parser.add_argument("vault", help="encrypted vault file to edit")
    parser.add_argument("--editor", help="editor command (default: $EDITOR, $VISUAL, vi)")
    args = parser.parse_args(argv)

    path = Path(os.path.abspath(args.vault))
    if not path.is_file():
        print(f"no such vault file: {path}", file=sys.stderr)
        return 2
    with open(path, "rb") as handle:
        head = handle.read(4096)
    if VAULT_MARKER not in head:
        return refuse(f"{path} is not an encrypted vault; encrypt it first")
    before = fingerprint(path)

    try:
        vault = load_lib()
        original = read_plaintext(path, vault)
        original_text = original.decode("utf-8")
    except UnicodeDecodeError:
        print(f"{path} is not a UTF-8 vault", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001 - the CLI must show a clean error
        print(f"could not decrypt {path}: {error}", file=sys.stderr)
        return 1

    handle, plain = tempfile.mkstemp(prefix="vault-edit-", suffix=".yml")
    with os.fdopen(handle, "wb") as out:
        out.write(original)

    rc = subprocess.run(editor_command(args.editor) + [plain]).returncode
    if rc != 0:
        refuse(f"the editor exited with status {rc}", keep=plain)
        return rc

    with open(plain, encoding="utf-8") as handle:
        text = handle.read()
    if text == original_text:
        os.unlink(plain)
        print("No changes; the vault is untouched.")
        return 0
    if fingerprint(path) != before:
        return refuse(
            "it changed while you were editing, so saving would drop the secrets "
            "written in the meantime; merge them into the edited text and re-run",
            keep=plain,
        )

    content = text if text.endswith("\n") else text + "\n"
    _, blocks = split_blocks(content)
    if not blocks:
        return refuse("the edited text has no top-level keys", keep=plain)
    ordered = sort_text(content)
    if ordered is None or line_bag(content) != line_bag(ordered):
        return refuse("the edited text does not normalise", keep=plain)

    try:
        write_encrypted(path, ordered.encode("utf-8"), vault)
    except Exception as error:  # noqa: BLE001
        return refuse(f"encryption failed ({error})", keep=plain)
    os.unlink(plain)
    return 0


if __name__ == "__main__":
    sys.exit(main())
