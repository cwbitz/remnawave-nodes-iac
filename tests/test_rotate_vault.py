"""Coverage for ``scripts/rotate_vault.py`` and its policy checks."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

MARKER = "$ANSIBLE_VAULT;1.1;AES256\n"

FAKE_VAULT = """#!/bin/sh
cmd=$1; shift
case "$cmd" in
  view)
    sed '1d' "$1"
    ;;
  encrypt)
    out=$2; src=$3
    { printf '$ANSIBLE_VAULT;1.1;AES256\\n'; cat "$src"; } > "$out"
    ;;
  *)
    echo "unexpected ansible-vault command: $cmd" >&2
    exit 2
    ;;
esac
"""

VAULT_TEXT = (
    "---\n"
    'vault_alpha: "alpha-secret"\n'
    'vault_api_key: "api-secret"\n'
    'vault_zeta: "zeta-secret"\n'
)

POLICY = """\
vault_alpha:
  owner: project
  rotate: delete-redeploy
vault_api_key:
  owner: operator
  rotate: never
vault_zeta:
  owner: persistent
  rotate: never
"""

SECTIONED_VAULT = """\
---
# ==============================================================================
# 1. Operator Credentials
# ==============================================================================
vault_api_key: "api-secret"

# ==============================================================================
# 2. Service & Integration Credentials
# ==============================================================================
vault_alpha: "alpha-secret"

# ==============================================================================
# 3. Internal & Recovery Secrets
# ==============================================================================
vault_zeta: "zeta-secret"
"""


def make_executable(path):
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def setup(tmp_path, write_file, text=VAULT_TEXT):
    vault_bin = make_executable(write_file("fake-ansible-vault", FAKE_VAULT))
    vault = write_file("vault.yml", MARKER + text, mode=0o600)
    policy = write_file("policy.yml", POLICY)
    backup = tmp_path / "backup"
    return vault_bin, vault, policy, backup


def test_default_rotates_only_eligible_key_and_applies(tmp_path, run_python, write_file):
    vault_bin, vault, policy, backup = setup(tmp_path, write_file)
    applied = tmp_path / "applied"
    result = run_python(
        "rotate_vault.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--host",
        "host-1",
        "--apply",
        f"touch {applied}",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )

    assert result.returncode == 0, result.stderr
    assert "rotating vault keys: vault_alpha" in result.stdout
    assert "alpha-secret" not in result.stdout + result.stderr
    assert applied.exists()
    content = vault.read_text()
    assert content.startswith(MARKER)
    assert "vault_alpha" not in content
    assert 'vault_api_key: "api-secret"' in content
    assert 'vault_zeta: "zeta-secret"' in content
    backups = sorted(backup.glob("vault-*.yml"))
    assert len(backups) == 1
    assert os.stat(backups[0]).st_mode & 0o777 == 0o600
    assert os.stat(vault).st_mode & 0o777 == 0o600


def test_never_key_is_rejected_even_when_named(tmp_path, run_python, write_file):
    vault_bin, vault, policy, backup = setup(tmp_path, write_file)
    before = vault.read_bytes()
    result = run_python(
        "rotate_vault.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--host",
        "host-1",
        "--keys",
        "vault_api_key",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )

    assert result.returncode == 2
    assert "rotate: never" in result.stderr
    assert "vault_api_key" in result.stderr
    assert vault.read_bytes() == before
    assert not backup.exists()


def test_sectioned_vault_keeps_layout(tmp_path, run_python, write_file):
    vault_bin, vault, policy, backup = setup(tmp_path, write_file, SECTIONED_VAULT)
    result = run_python(
        "rotate_vault.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--host",
        "host-1",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )

    assert result.returncode == 0, result.stderr
    content = vault.read_text()
    assert "# 1. Operator Credentials" in content
    assert "# 2. Service & Integration Credentials" in content
    assert "# 3. Internal & Recovery Secrets" in content
    assert "vault_alpha" not in content
    assert 'vault_api_key: "api-secret"' in content
    assert 'vault_zeta: "zeta-secret"' in content


def test_dry_run_changes_nothing(tmp_path, run_python, write_file):
    vault_bin, vault, policy, backup = setup(tmp_path, write_file)
    before = vault.read_bytes()
    applied = tmp_path / "applied"
    result = run_python(
        "rotate_vault.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--host",
        "host-1",
        "--dry-run",
        "--apply",
        f"touch {applied}",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )

    assert result.returncode == 0, result.stderr
    assert "would rotate (delete-redeploy): vault_alpha" in result.stdout
    assert vault.read_bytes() == before
    assert not backup.exists()
    assert not applied.exists()


def test_api_handler_is_invoked_with_keys_and_host(tmp_path, run_python, write_file):
    vault_bin, vault, _, backup = setup(tmp_path, write_file)
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    shutil.copy2(Path(__file__).resolve().parents[1] / "scripts/rotate_vault.py", repo / "scripts/rotate_vault.py")
    record = tmp_path / "handler-record"
    (repo / "scripts/handler.py").write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "args = sys.argv[1:]\n"
        "values = {args[index]: args[index + 1] for index in (0, 2, 4)}\n"
        "open(%r, 'w').write(values['--host'] + '|' + values['--keys'])\n" % str(record),
        encoding="utf-8",
    )
    policy = write_file(
        "handler-policy.yml",
        "vault_alpha:\n"
        "  owner: project\n"
        "  rotate: delete-redeploy\n"
        "vault_api_key:\n"
        "  owner: service\n"
        "  rotate: api-handler\n"
        "  handler: scripts/handler.py\n"
        "vault_zeta:\n"
        "  owner: persistent\n"
        "  rotate: never\n",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(repo / "scripts/rotate_vault.py"),
            str(vault),
            "--policy",
            str(policy),
            "--backup-dir",
            str(backup),
            "--host",
            "host-1",
            "--keys",
            "vault_api_key vault_alpha",
        ],
        capture_output=True,
        text=True,
        env={**os.environ, "ANSIBLE_VAULT_BIN": str(vault_bin)},
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert record.read_text() == "host-1|vault_api_key"
    content = vault.read_text()
    assert 'vault_api_key: "api-secret"' in content
    assert "vault_alpha" not in content
    assert 'vault_zeta: "zeta-secret"' in content
    assert len(list(backup.glob("vault-*.yml"))) == 1


def test_check_policy_accepts_declared_keys_and_reports_missing(tmp_path, run_python, write_file):
    (tmp_path / "roles/app/tasks").mkdir(parents=True)
    (tmp_path / "roles/app/tasks/main.yml").write_text(
        "vault:\n  - {{ vault_alpha }}\n", encoding="utf-8"
    )
    (tmp_path / "inventory/host_vars/example").mkdir(parents=True)
    (tmp_path / "inventory/host_vars/example/vault.yml.example").write_text(
        'vault_alpha: ""\nvault_zeta: ""\n', encoding="utf-8"
    )
    # Copy the real script into the temp root so --check-policy sees this repo root.
    source = os.path.join(os.path.dirname(__file__), "..", "scripts", "rotate_vault.py")
    (tmp_path / "scripts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "scripts/rotate_vault.py").write_text(open(source, encoding="utf-8").read(), encoding="utf-8")
    policy = write_file(
        "policy.yml",
        "vault_alpha:\n"
        "  owner: project\n"
        "  rotate: delete-redeploy\n"
        "vault_zeta:\n"
        "  owner: persistent\n"
        "  rotate: never\n",
    )

    ok = run_python("rotate_vault.py", "--check-policy", policy, "--root", tmp_path)
    assert ok.returncode == 0, ok.stderr
    assert "OK" in ok.stdout

    broken = write_file(
        "broken-policy.yml",
        "vault_alpha:\n  owner: project\n  rotate: delete-redeploy\n",
    )
    failed = run_python("rotate_vault.py", "--check-policy", broken, "--root", tmp_path)
    assert failed.returncode == 1
    assert "missing policy entry for vault_zeta" in failed.stderr


def test_policy_rejects_unsafe_delete_and_missing_handler(tmp_path, run_python, write_file):
    (tmp_path / "roles").mkdir()
    (tmp_path / "inventory/host_vars/example").mkdir(parents=True)
    (tmp_path / "inventory/host_vars/example/vault.yml.example").write_text(
        'vault_admin_password: ""\nvault_api_key: ""\n', encoding="utf-8"
    )
    policy = write_file(
        "policy.yml",
        "vault_admin_password:\n"
        "  owner: project\n"
        "  rotate: delete-redeploy\n"
        "vault_api_key:\n"
        "  owner: service\n"
        "  rotate: api-handler\n"
        "  handler: scripts/missing.py\n",
    )
    result = run_python(
        "rotate_vault.py",
        "--check-policy",
        policy,
        "--root",
        tmp_path,
    )
    assert result.returncode == 1
    assert "delete-redeploy is refused" in result.stderr
    assert "handler script not found" in result.stderr


def test_skips_key_when_component_gate_is_disabled(tmp_path, run_python, write_file):
    vault_bin, vault, _, backup = setup(tmp_path, write_file)
    before = vault.read_bytes()
    applied = tmp_path / "applied"
    policy = write_file(
        "gated-policy.yml",
        "vault_alpha:\n"
        "  owner: project\n"
        "  rotate: delete-redeploy\n"
        "  gate: apps.hms.sonarr.enable\n",
    )
    inventory = write_file(
        "gated-hosts.yml",
        "all:\n"
        "  hosts:\n"
        "    host-1:\n"
        "      apps:\n"
        "        hms:\n"
        "          sonarr:\n"
        "            enable: false\n",
    )
    result = run_python(
        "rotate_vault.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--host",
        "host-1",
        "--inventory",
        inventory,
        "--apply",
        f"touch {applied}",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )
    assert result.returncode == 0, result.stderr
    assert "skipping disabled component key: vault_alpha" in result.stdout
    assert vault.read_bytes() == before
    assert not applied.exists()
    assert not backup.exists()
