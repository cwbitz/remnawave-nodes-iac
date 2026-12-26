#!/usr/bin/env python3
"""Set one or more vault secrets from hidden input, then apply the deploy.

Each key must be declared in ``rotate_policy.yml``. Values are read through a
hidden prompt (never from argv or environment); ``--stdin-json`` is available
for non-interactive automation. The encrypted vault is backed up first, updated
atomically, verified by decrypting it back, and then the apply command runs so
the new desired state reaches the managed host.

Usage:
  set_vault_secret.py <vault.yml> --policy FILE --backup-dir DIR --keys "k1 k2"
                      [--apply "COMMAND"]
  set_vault_secret.py <vault.yml> --policy FILE --backup-dir DIR --keys "k1 k2"
                      --stdin-json [--apply "COMMAND"]
"""

from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
from argparse import ArgumentParser
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from format_vault import extract_blocks, template_layout  # noqa: E402
from rotate_vault import (  # noqa: E402
    PolicyError,
    VAULT_MARKER,
    backup,
    decrypt,
    encrypt,
    PAM_KEY_RE,
    load_hostvars,
    parse_policy,
    split_keys,
    validate_policy_entries,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEMPLATE = ROOT / "inventory" / "host_vars" / "example" / "vault.yml.example"
PROXMOX_TEMPLATE = ROOT / "ansible" / "inventory" / "host_vars" / "example" / "vault.yml.example"
FALLBACK_SECTION = 1


def read_interactive(key: str) -> str:
    for _ in range(3):
        first = getpass.getpass(f"New value for {key} (hidden): ")
        if not first:
            print(f"ERROR: empty value for {key}", file=sys.stderr)
            continue
        second = getpass.getpass(f"Repeat {key}: ")
        if first != second:
            print(f"ERROR: values for {key} do not match", file=sys.stderr)
            continue
        return first
    raise ValueError(f"could not read a non-empty confirmed value for {key}")


def read_stdin_values(requested: list[str]) -> dict[str, str]:
    try:
        data = json.load(sys.stdin)
    except ValueError as error:
        raise ValueError(f"invalid JSON on stdin: {error}") from error
    if not isinstance(data, dict):
        raise ValueError("stdin JSON must be an object mapping vault keys to values")
    unknown = sorted(set(data) - set(requested))
    missing = [key for key in requested if key not in data]
    if unknown or missing:
        details = []
        if unknown:
            details.append("unexpected keys: " + ", ".join(unknown))
        if missing:
            details.append("missing keys: " + ", ".join(missing))
        raise ValueError("; ".join(details))
    values: dict[str, str] = {}
    for key in requested:
        value = data[key]
        if not isinstance(value, str) or not value:
            raise ValueError(f"value for {key} must be a non-empty string")
        values[key] = value
    return values


def render_updated(content: str, updates: dict[str, str], template_path: Path) -> str:
    blocks = extract_blocks(content)
    if not blocks:
        raise ValueError("no top-level keys found in the vault")
    for key, value in updates.items():
        blocks[key] = [f"{key}: {json.dumps(value, ensure_ascii=False)}\n"]
    try:
        headers, key_to_section = template_layout(template_path)
    except (OSError, ValueError):
        preamble = "---\n" if content.lstrip().startswith("---") else ""
        rendered = preamble + "".join(
            line for key in sorted(blocks) for line in blocks[key]
        )
        if extract_blocks(rendered) != blocks:
            raise ValueError("updated vault does not round-trip the key blocks")
        return rendered

    by_section: list[list[str]] = [[] for _ in headers]
    for key in sorted(blocks):
        section = key_to_section.get(key, FALLBACK_SECTION)
        if not 0 <= section < len(headers):
            section = FALLBACK_SECTION
        by_section[section].append(key)

    preamble = "---\n" if content.lstrip().startswith("---") else ""
    out = [preamble]
    for header, keys in zip(headers, by_section):
        out.extend(header)
        for key in keys:
            out.extend(blocks[key])
    rendered = "".join(out)
    if extract_blocks(rendered) != blocks:
        raise ValueError("updated vault does not round-trip the key blocks")
    return rendered


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("vault", help="encrypted host vault")
    parser.add_argument("--policy", required=True, help="vault rotate policy file")
    parser.add_argument("--backup-dir", required=True, help="directory for the encrypted vault backup")
    parser.add_argument("--keys", required=True, help="space/comma separated vault keys")
    parser.add_argument("--apply", default="", help="command to apply the new vault value")
    parser.add_argument("--host", help="managed host name (required for PAM keys)")
    parser.add_argument("--inventory", help="inventory file used for PAM fallback checks")
    parser.add_argument("--stdin-json", action="store_true", help="read a JSON key/value object from stdin")
    parser.add_argument("--template", help="section template for the vault layout")
    args = parser.parse_args(argv)

    requested = list(dict.fromkeys(split_keys(args.keys)))
    if not requested:
        print("ERROR: pass at least one vault key", file=sys.stderr)
        return 2

    policy_path = Path(args.policy).resolve()
    try:
        entries = parse_policy(policy_path)
        errors = validate_policy_entries(policy_path, entries)
        if errors:
            raise PolicyError("; ".join(errors))
        unknown = [key for key in requested if key not in entries]
        if unknown:
            raise PolicyError("unknown vault key(s): " + ", ".join(unknown))
        persistent = [key for key in requested if entries[key]["owner"] == "persistent"]
        if persistent:
            raise PolicyError(
                "refusing make set for persistent key(s) "
                + ", ".join(persistent)
                + "; changing data/encryption state keys requires a restore-aware runbook"
            )
        manual = [key for key in requested if entries[key].get("set", "manual") != "apply"]
        if manual:
            raise PolicyError(
                "make set is not supported for key(s) declared set: manual: "
                + ", ".join(manual)
                + "; use make edit with the key's runbook instead"
            )
        pam_keys = [key for key in requested if PAM_KEY_RE.match(key)]
        if pam_keys:
            if not args.host:
                raise PolicyError("PAM keys require --host for the independent bootstrap fallback check")
            inventory = Path(args.inventory) if args.inventory else ROOT / "inventory" / "hosts.yml"
            hostvars = load_hostvars(ROOT, args.host, inventory)
            users = hostvars.get("users") or {}
            iac_key = (((users.get("iac") or {}).get("ssh") or {}).get("private_key") or "")
            root_key = (((users.get("root") or {}).get("ssh") or {}).get("private_key") or "")
            admin_key = (((users.get("admin") or {}).get("ssh") or {}).get("private_key") or "")
            root_pw = hostvars.get("vault_user_root_pam_password") or ""
            if not (
                str(iac_key).strip()
                or str(root_key).strip()
                or str(admin_key).strip()
                or str(root_pw).strip()
            ):
                raise PolicyError(
                    "refusing PAM key set without an independent bootstrap path: configure "
                    "users.iac.ssh.private_key, users.root.ssh.private_key, "
                    "users.admin.ssh.private_key, or vault_user_root_pam_password "
                    "so bootstrap can connect after the vault changes"
                )
        verifications = {key: entries[key].get("verify", "manual") for key in requested}
        try:
            if args.stdin_json:
                values = read_stdin_values(requested)
            else:
                values = {key: read_interactive(key) for key in requested}
        except (EOFError, KeyboardInterrupt):
            print("ERROR: input cancelled; vault unchanged", file=sys.stderr)
            return 1
        except ValueError as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 2

        path = Path(args.vault)
        if not path.is_file():
            print(f"ERROR: no vault at {path}", file=sys.stderr)
            return 1
        if VAULT_MARKER not in path.read_bytes()[:4096]:
            print(f"ERROR: {path} is not an encrypted vault", file=sys.stderr)
            return 1

        vault_bin = os.environ.get("ANSIBLE_VAULT_BIN") or "ansible-vault"
        content = decrypt(vault_bin, path)
        if args.template:
            template_path = Path(args.template)
            if not template_path.is_absolute():
                template_path = ROOT / template_path
        else:
            template_path = DEFAULT_TEMPLATE if DEFAULT_TEMPLATE.is_file() else PROXMOX_TEMPLATE
        rendered = render_updated(content, values, template_path)
        backup_path = backup(path, Path(args.backup_dir))
        encrypt(vault_bin, rendered, path)
        print("updated vault keys: " + ", ".join(requested))
        print(f"backup: {backup_path}")
    except (PolicyError, ValueError, OSError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    if args.apply:
        result = subprocess.run(args.apply, shell=True)
        if result.returncode != 0:
            print("ERROR: apply failed; the new vault value is retained. Fix the failure and re-run the apply command.", file=sys.stderr)
            return result.returncode
        for key, verify in verifications.items():
            if verify == "manual":
                print(f"verification required after apply: {key}")
            elif verify == "shadow":
                print(f"shadow hash verified during apply: {key}")
            else:
                print(f"applied and verified by deploy: {key}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
