#!/usr/bin/env python3
"""Rotate eligible vault secrets according to the per-project policy.

The policy file is the single source of truth: every ``vault_*`` key used by
the project is declared with its ``owner`` and its ``rotate`` strategy.

  owner   operator | project | service | persistent
  rotate  delete-redeploy | api-handler | never
  set     apply | manual (default manual)
  verify  deploy | shadow | manual (default manual)
  gate    comma-separated apps.*.enable paths (disabled gates are skipped)

``delete-redeploy`` removes the key from the encrypted vault so the following
deploy regenerates it; only project-owned, non-persistent credentials may use
it. ``api-handler`` invokes the declared handler script, which rotates a paired
credential through the service API and writes it back atomically. ``never``
keys are rejected even when requested explicitly.

Usage:
  rotate_vault.py <vault.yml> --policy FILE --backup-dir DIR
                  [--host HOST] [--keys "key1 key2"] [--apply "COMMAND"]
                  [--dry-run]
  rotate_vault.py --check-policy FILE [--root REPO_ROOT]
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from argparse import ArgumentParser
from datetime import datetime, timezone
from pathlib import Path

VAULT_MARKER = b"$ANSIBLE_VAULT"
KEY_LINE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*:")
VAULT_KEY_RE = re.compile(r"^vault_[a-z0-9_]+$")
POLICY_KEY_RE = re.compile(r"^(vault_[a-z0-9_]+):\s*$")
POLICY_FIELD_RE = re.compile(r"^  (owner|rotate|handler|set|verify|gate):\s*(\S+)\s*$")
SECTION_TITLE_RE = re.compile(
    r"^#\s+([123])\.\s+(Operator Credentials|Service & Integration Credentials|Internal & Recovery Secrets)\s*$"
)
BANNER_RE = re.compile(r"^#\s*=+\s*$")

ALLOWED_OWNERS = {"operator", "project", "service", "persistent"}
ALLOWED_ROTATE = {"never", "delete-redeploy", "api-handler"}
ALLOWED_SET = {"apply", "manual"}
ALLOWED_VERIFY = {"deploy", "shadow", "manual"}
GATE_PART_RE = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*$")
PAM_KEY_RE = re.compile(r"^vault_user_(?:admin|iac)_pam_password$")
SAFE_DELETE_OWNER = "project"
UNSAFE_DELETE_PATTERN = re.compile(
    r"(password|passphrase|privkey|secret_key|encryption_key|jwt_secret"
    r"|pepper|shortid|setup_key|node_secret|webhook_secret|app_secret|obfs|config)"
)
SAFE_DELETE_NAME = re.compile(r"^vault_[a-z0-9_]+$")
IGNORED_VAULT_NAMES = {
    "vault_b64",
    "vault_bin",
    "vault_data",
    "vault_dir",
    "vault_encrypted",
    "vault_file",
    "vault_host",
    "vault_hosts",
    "vault_id",
    "vault_keys",
    "vault_password",
    "vault_password_file",
    "vault_plain",
    "vault_raw",
    "vault_stat",
    "vault_tmp",
    "vault_var",
    "vault_view",
}
VAULT_REFERENCE_RE = re.compile(r"(?<![A-Za-z0-9_])vault_[a-z0-9_]+")


class PolicyError(ValueError):
    pass


def split_keys(value: str) -> list[str]:
    return [item for item in value.replace(",", " ").split() if item]


def parse_policy(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        raise PolicyError(f"policy file not found: {path}")
    entries: dict[str, dict[str, str]] = {}
    current: str | None = None
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.rstrip()
        if not line or line == "---" or line.lstrip().startswith("#"):
            continue
        key_match = POLICY_KEY_RE.match(line)
        if key_match:
            key = key_match.group(1)
            if key in entries:
                raise PolicyError(f"{path}:{number}: duplicate key {key}")
            entries[key] = {}
            current = key
            continue
        field_match = POLICY_FIELD_RE.match(line)
        if not field_match or current is None:
            raise PolicyError(f"{path}:{number}: invalid policy line: {raw!r}")
        field, value = field_match.groups()
        if field in entries[current]:
            raise PolicyError(f"{path}:{number}: duplicate field {field} for {current}")
        entries[current][field] = value
    if not entries:
        raise PolicyError(f"{path}: no vault keys declared")
    return entries


def validate_policy_entries(
    policy_path: Path, entries: dict[str, dict[str, str]], root: Path | None = None
) -> list[str]:
    errors: list[str] = []
    root = root or Path(__file__).resolve().parents[1]
    keys = list(entries)
    if keys != sorted(keys):
        errors.append(f"{policy_path}: keys must be sorted alphabetically")

    for key, entry in entries.items():
        if not VAULT_KEY_RE.match(key):
            errors.append(f"{policy_path}: invalid vault key name: {key}")
            continue
        owner = entry.get("owner")
        rotate = entry.get("rotate")
        handler = entry.get("handler")
        if owner not in ALLOWED_OWNERS:
            errors.append(
                f"{policy_path}: {key}: owner must be one of {sorted(ALLOWED_OWNERS)}, got {owner!r}"
            )
        if rotate not in ALLOWED_ROTATE:
            errors.append(
                f"{policy_path}: {key}: rotate must be one of {sorted(ALLOWED_ROTATE)}, got {rotate!r}"
            )
            continue
        set_strategy = entry.get("set", "manual")
        verify = entry.get("verify", "manual")
        gate = entry.get("gate")
        if set_strategy not in ALLOWED_SET:
            errors.append(
                f"{policy_path}: {key}: set must be one of {sorted(ALLOWED_SET)}, got {set_strategy!r}"
            )
        if verify not in ALLOWED_VERIFY:
            errors.append(
                f"{policy_path}: {key}: verify must be one of {sorted(ALLOWED_VERIFY)}, got {verify!r}"
            )
        if owner == "persistent" and set_strategy != "manual":
            errors.append(f"{policy_path}: {key}: persistent keys require set: manual")
        if set_strategy == "manual" and verify in {"deploy", "shadow"}:
            errors.append(f"{policy_path}: {key}: manual set keys require verify: manual")
        if verify == "shadow" and (set_strategy != "apply" or not PAM_KEY_RE.match(key)):
            errors.append(f"{policy_path}: {key}: verify: shadow requires set: apply and a managed PAM key")
        if gate:
            for part in gate.split(","):
                if not GATE_PART_RE.match(part):
                    errors.append(f"{policy_path}: {key}: invalid gate path {part!r}")
        if rotate == "delete-redeploy":
            if owner != SAFE_DELETE_OWNER:
                errors.append(
                    f"{policy_path}: {key}: delete-redeploy requires owner: {SAFE_DELETE_OWNER}, got {owner!r}"
                )
            if UNSAFE_DELETE_PATTERN.search(key):
                errors.append(
                    f"{policy_path}: {key}: delete-redeploy is refused for passwords, persistent keys and state secrets"
                )
            if not SAFE_DELETE_NAME.match(key):
                errors.append(f"{policy_path}: {key}: invalid vault key name")
            if handler:
                errors.append(f"{policy_path}: {key}: handler is only valid with rotate: api-handler")
        elif rotate == "api-handler":
            if not handler:
                errors.append(f"{policy_path}: {key}: api-handler requires a handler script")
            else:
                candidate = Path(handler)
                if candidate.is_absolute() or ".." in candidate.parts:
                    errors.append(
                        f"{policy_path}: {key}: handler must be a repository-relative path, got {handler!r}"
                    )
                elif not (root / candidate).is_file():
                    errors.append(f"{policy_path}: {key}: handler script not found: {root / candidate}")
        elif handler:
            errors.append(f"{policy_path}: {key}: handler is only valid with rotate: api-handler")
    return errors


def scan_vault_keys(root: Path) -> tuple[set[str], set[str]]:
    example_keys: set[str] = set()
    for path in root.rglob("vault.yml.example"):
        if any(part in {"backup", "collections", ".cache", ".git"} for part in path.parts):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line in text.splitlines():
            match = re.match(r"^(vault_[a-z0-9_]+):", line)
            if match:
                example_keys.add(match.group(1))

    referenced: set[str] = set()
    for base in ("roles", "playbooks", "ansible/roles", "ansible/playbooks"):
        directory = root / base
        if not directory.is_dir():
            continue
        for path in list(directory.rglob("*.yml")) + list(directory.rglob("*.j2")):
            if any(part in {"backup", "collections", ".cache", ".git"} for part in path.parts):
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for match in VAULT_REFERENCE_RE.findall(text):
                if match.endswith("_") or match in IGNORED_VAULT_NAMES:
                    continue
                referenced.add(match)
    return example_keys, referenced


def check_policy(policy_path: Path, root: Path | None = None) -> list[str]:
    root = (root or Path(__file__).resolve().parents[1]).resolve()
    policy_path = policy_path if policy_path.is_absolute() else root / policy_path
    try:
        entries = parse_policy(policy_path)
    except PolicyError as error:
        return [str(error)]
    errors = validate_policy_entries(policy_path, entries, root)
    example_keys, referenced_keys = scan_vault_keys(root)
    required = example_keys | referenced_keys
    declared = set(entries)
    for key in sorted(required - declared):
        errors.append(f"{policy_path}: missing policy entry for {key}")
    for key in sorted(declared - required):
        errors.append(f"{policy_path}: policy entry does not match any vault key: {key}")
    return errors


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


def split_blocks(text: str) -> tuple[list[str], list[tuple[str, list[str]]]]:
    header: list[str] = []
    blocks: list[tuple[str, list[str]]] = []
    current: list[str] | None = None
    for line in text.splitlines(keepends=True):
        if KEY_LINE_RE.match(line):
            current = [line]
            blocks.append((line.split(":", 1)[0], current))
        elif current is None:
            header.append(line)
        else:
            current.append(line)
    return header, blocks


def split_sections(text: str):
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
        while end < len(lines) and lines[end].startswith("#") and not KEY_LINE_RE.match(lines[end]):
            end += 1
        body_end = starts[position + 1] if position + 1 < len(starts) else len(lines)
        header = lines[start:end]
        title = SECTION_TITLE_RE.match(lines[title_index].rstrip("\r\n")).group(0)[2:].strip()
        body_header, blocks = split_blocks("".join(lines[end:body_end]))
        sections.append((title, header, body_header, blocks))
    return preamble, sections


def render_sections(preamble, sections) -> str:
    out = list(preamble)
    for _, header, body_header, blocks in sections:
        out.extend(header)
        out.extend(body_header)
        for _, block in blocks:
            out.extend(block)
    return "".join(out)


def load_hostvars(root: Path, host: str, inventory: Path) -> dict:
    if not inventory.is_file():
        raise RuntimeError(f"inventory file not found for gate evaluation: {inventory}")
    result = subprocess.run(
        ["ansible-inventory", "-i", str(inventory), "--list"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"ansible-inventory failed for gate evaluation: {result.stderr.strip()}")
    data = json.loads(result.stdout)
    hostvars = data.get("_meta", {}).get("hostvars", {}).get(host)
    if hostvars is None:
        raise RuntimeError(f"host {host!r} not found in inventory {inventory}")
    return hostvars


def gate_enabled(entry: dict[str, str], hostvars: dict) -> bool:
    gate = entry.get("gate")
    if not gate:
        return True
    for path in gate.split(","):
        value = hostvars
        for part in path.split("."):
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                value = True
                break
        if isinstance(value, str):
            enabled = value.strip().lower() not in {"", "0", "false", "no", "off"}
        else:
            enabled = bool(value)
        if not enabled:
            return False
    return True


def keys_in_text(text: str) -> set[str]:
    sectioned = split_sections(text)
    if sectioned is not None:
        return {name for _, _, _, blocks in sectioned[1] for name, _ in blocks}
    return {name for name, _ in split_blocks(text)[1]}


def remove_key_blocks(text: str, removed_names: list[str] | set[str]) -> tuple[str, str]:
    removed = set(removed_names)
    sectioned = split_sections(text)
    if sectioned is not None:
        preamble, sections = sectioned
        removed_lines: list[str] = []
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
    removed_lines: list[str] = []
    for name, block in blocks:
        if name in removed:
            removed_lines.extend(block)
        else:
            kept_blocks.append((name, block))
    rewritten = "".join(
        header
        + [line for _, block in sorted(kept_blocks, key=lambda block: block[0]) for line in block]
    )
    return rewritten, "".join(removed_lines)


def line_bag(text: str) -> list[str]:
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return sorted(lines)


def decrypt(vault_bin: str, path: Path) -> str:
    result = subprocess.run([vault_bin, "view", str(path)], capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"could not decrypt {path}")
    text = result.stdout.decode("utf-8")
    return text if text.endswith("\n") else text + "\n"


def encrypt(vault_bin: str, text: str, path: Path) -> None:
    target = path.resolve()
    with tempfile.TemporaryDirectory(dir=str(target.parent), prefix=".rotate-") as tmp:
        plain = Path(tmp) / "plain.yml"
        encrypted = Path(tmp) / "vault.yml"
        plain.write_text(text, encoding="utf-8")
        result = subprocess.run(
            [vault_bin, "encrypt", "--output", str(encrypted), str(plain)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"encryption failed: {result.stderr.strip()}")
        check = subprocess.run([vault_bin, "view", str(encrypted)], capture_output=True)
        if check.returncode != 0 or check.stdout.decode("utf-8") != text:
            raise RuntimeError("refusing to write the vault: encrypted result did not round-trip")
        os.chmod(encrypted, target.stat().st_mode & 0o777)
        os.replace(encrypted, target)


def resolve_requested(
    entries: dict[str, dict[str, str]], requested_keys: list[str]
) -> tuple[list[str], dict[str, list[str]]]:
    if requested_keys:
        unknown = [key for key in requested_keys if key not in entries]
        if unknown:
            raise PolicyError("unknown rotate key(s): " + ", ".join(unknown))
        denied = [key for key in requested_keys if entries[key]["rotate"] == "never"]
        if denied:
            details = ", ".join(f"{key} ({entries[key]['owner']})" for key in denied)
            raise PolicyError(
                "refusing to rotate keys declared rotate: never: " + details
            )
        selected = sorted(dict.fromkeys(requested_keys))
    else:
        selected = sorted(key for key, entry in entries.items() if entry["rotate"] != "never")
        if not selected:
            raise PolicyError(
                "no keys are eligible for automatic rotation in the policy; "
                "every vault key is declared rotate: never"
            )
    delete_keys = [key for key in selected if entries[key]["rotate"] == "delete-redeploy"]
    handlers: dict[str, list[str]] = {}
    for key in selected:
        if entries[key]["rotate"] == "api-handler":
            handlers.setdefault(entries[key]["handler"], []).append(key)
    return delete_keys, handlers


def main(argv=None) -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("vault", nargs="?", help="encrypted host vault")
    parser.add_argument("--policy", help="vault rotate policy file")
    parser.add_argument("--backup-dir", help="directory for the encrypted vault backup")
    parser.add_argument("--host", default="", help="managed host name (for API handlers)")
    parser.add_argument("--keys", default="", help="space/comma separated keys to rotate")
    parser.add_argument("--apply", default="", help="command to run after the vault changes")
    parser.add_argument("--inventory", help="inventory file used to evaluate policy gates")
    parser.add_argument("--dry-run", action="store_true", help="report the plan without changing anything")
    parser.add_argument("--check-policy", metavar="FILE", help="validate a policy file and exit")
    parser.add_argument("--root", help="repository root for --check-policy")
    args = parser.parse_args(argv)

    if args.check_policy:
        errors = check_policy(Path(args.check_policy), Path(args.root) if args.root else None)
        if errors:
            for error in errors:
                print(f"ERROR: {error}", file=sys.stderr)
            return 1
        entries = parse_policy(
            (Path(args.root) / args.check_policy) if args.root and not Path(args.check_policy).is_absolute() else Path(args.check_policy)
        )
        auto = sorted(key for key, entry in entries.items() if entry["rotate"] != "never")
        print(
            f"vault_rotate_policy: OK ({len(entries)} keys, {len(auto)} auto-rotatable)"
        )
        return 0

    if not args.vault or not args.policy or not args.backup_dir:
        parser.print_usage(sys.stderr)
        print("ERROR: vault, --policy and --backup-dir are required", file=sys.stderr)
        return 2

    policy_path = Path(args.policy).resolve()
    try:
        entries = parse_policy(policy_path)
        errors = validate_policy_entries(policy_path, entries)
        if errors:
            raise PolicyError("; ".join(errors))
        delete_keys, handlers = resolve_requested(entries, split_keys(args.keys))
    except PolicyError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2

    if handlers and not args.host:
        print("ERROR: --host is required when the selection includes an api-handler key", file=sys.stderr)
        return 2

    root = Path(__file__).resolve().parents[1]
    gated = {key: entries[key].get("gate") for key in list(delete_keys) + [k for keys in handlers.values() for k in keys] if entries[key].get("gate")}
    skipped: list[str] = []
    if gated and args.host:
        inventory = Path(args.inventory) if args.inventory else root / "inventory" / "hosts.yml"
        try:
            hostvars = load_hostvars(root, args.host, inventory)
        except (OSError, ValueError, RuntimeError) as error:
            print(f"ERROR: {error}", file=sys.stderr)
            return 1
        active_delete = []
        for key in delete_keys:
            if gate_enabled(entries[key], hostvars):
                active_delete.append(key)
            else:
                skipped.append(key)
        delete_keys = active_delete
        active_handlers: dict[str, list[str]] = {}
        for handler, keys in handlers.items():
            kept = []
            for key in keys:
                if gate_enabled(entries[key], hostvars):
                    kept.append(key)
                else:
                    skipped.append(key)
            if kept:
                active_handlers[handler] = kept
        handlers = active_handlers
    for key in skipped:
        print(f"skipping disabled component key: {key} (gate {entries[key]['gate']})")

    if args.dry_run:
        if handlers:
            for handler, keys in handlers.items():
                print(f"would run handler {handler}: {', '.join(keys)}")
        if delete_keys:
            print("would rotate (delete-redeploy): " + ", ".join(delete_keys))
        if not delete_keys and not handlers and skipped:
            print("nothing to rotate: selected component gates are disabled")
        return 0

    path = Path(args.vault)
    if not path.is_file():
        print(f"no vault at {path}; nothing to rotate", file=sys.stderr)
        return 1
    if VAULT_MARKER not in path.read_bytes()[:4096]:
        print(f"{path} is not an encrypted vault", file=sys.stderr)
        return 1
    if not delete_keys and not handlers and skipped:
        return 0

    vault_bin = os.environ.get("ANSIBLE_VAULT_BIN") or "ansible-vault"
    backup_path: Path | None = None

    def ensure_backup() -> Path:
        nonlocal backup_path
        if backup_path is None:
            backup_path = backup(path, Path(args.backup_dir))
        return backup_path

    try:
        for handler, keys in handlers.items():
            handler_path = root / handler
            ensure_backup()
            result = subprocess.run(
                [
                    sys.executable,
                    str(handler_path),
                    "--vault",
                    str(path),
                    "--host",
                    args.host,
                    "--keys",
                    ",".join(keys),
                ],
                cwd=str(root),
            )
            if result.returncode != 0:
                print(f"ERROR: rotate handler failed: {handler}", file=sys.stderr)
                return result.returncode
            print(f"handler {handler} rotated: {', '.join(keys)}")

        if delete_keys:
            content = decrypt(vault_bin, path)
            present = [key for key in delete_keys if key in keys_in_text(content)]
            if present:
                ensure_backup()
                rewritten, removed = remove_key_blocks(content, present)
                if sorted(line_bag(rewritten) + line_bag(removed)) != line_bag(content):
                    raise RuntimeError("refusing to rewrite the vault: text does not round-trip")
                encrypt(vault_bin, rewritten, path)
                print("rotating vault keys: " + ", ".join(present))
            elif not handlers:
                print("nothing to remove from the vault; regenerating/apply will still run")
    except RuntimeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    if backup_path is not None:
        print(f"backup: {backup_path}")

    if args.apply:
        result = subprocess.run(args.apply, shell=True)
        return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
