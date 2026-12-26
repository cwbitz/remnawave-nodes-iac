"""Coverage for ``scripts/set_vault_secret.py``."""
from __future__ import annotations

import os
import stat
import subprocess
import sys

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

TEMPLATE = """\
# ==============================================================================
# 1. Operator Credentials
# ==============================================================================
vault_cloudflare_api_token: ""
vault_user_admin_pam_password: ""

# ==============================================================================
# 2. Service & Integration Credentials
# ==============================================================================
vault_manual_key: ""
vault_other: ""

# ==============================================================================
# 3. Internal & Recovery Secrets
# ==============================================================================
vault_encryption_key: ""
"""

VAULT_TEXT = """\
---
# ==============================================================================
# 1. Operator Credentials
# ==============================================================================
vault_cloudflare_api_token: ""

# ==============================================================================
# 2. Service & Integration Credentials
# ==============================================================================
vault_manual_key: "m"
vault_other: "x"

# ==============================================================================
# 3. Internal & Recovery Secrets
# ==============================================================================
vault_encryption_key: "old"
"""

POLICY = """\
---
vault_cloudflare_api_token:
  owner: operator
  rotate: never
  set: apply
  verify: manual
vault_encryption_key:
  owner: persistent
  rotate: never
  set: manual
  verify: manual
vault_manual_key:
  owner: operator
  rotate: never
  set: manual
  verify: manual
vault_other:
  owner: project
  rotate: never
  set: apply
  verify: deploy
vault_user_admin_pam_password:
  owner: project
  rotate: never
  set: apply
  verify: shadow
"""


def make_executable(path):
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def setup(tmp_path, write_file):
    vault_bin = make_executable(write_file("fake-ansible-vault", FAKE_VAULT))
    vault = write_file("vault.yml", MARKER + VAULT_TEXT, mode=0o600)
    policy = write_file("rotate_policy.yml", POLICY)
    template = write_file("vault.yml.example", TEMPLATE)
    backup = tmp_path / "backup"
    return vault_bin, vault, policy, template, backup


def test_sets_multiple_keys_from_stdin_json_and_applies(tmp_path, write_file):
    vault_bin, vault, policy, template, backup = setup(tmp_path, write_file)
    applied = tmp_path / "applied"
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "set_vault_secret.py")
    result = subprocess.run(
        [
            sys.executable,
            script,
            str(vault),
            "--policy",
            str(policy),
            "--backup-dir",
            str(backup),
            "--template",
            str(template),
            "--keys",
            "vault_cloudflare_api_token vault_other",
            "--stdin-json",
            "--apply",
            f"touch {applied}",
        ],
        input='{"vault_cloudflare_api_token":"cf-new-secret","vault_other":"other-new-secret"}',
        capture_output=True,
        text=True,
        env={**os.environ, "ANSIBLE_VAULT_BIN": str(vault_bin)},
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert "updated vault keys: vault_cloudflare_api_token, vault_other" in result.stdout
    assert "cf-new-secret" not in result.stdout + result.stderr
    assert "other-new-secret" not in result.stdout + result.stderr
    assert applied.exists()
    content = vault.read_text()
    assert content.startswith(MARKER)
    assert "# 1. Operator Credentials" in content
    assert "# 2. Service & Integration Credentials" in content
    assert "# 3. Internal & Recovery Secrets" in content
    assert 'vault_cloudflare_api_token: "cf-new-secret"' in content
    assert 'vault_other: "other-new-secret"' in content
    assert 'vault_manual_key: "m"' in content
    assert 'vault_encryption_key: "old"' in content
    backups = sorted(backup.glob("vault-*.yml"))
    assert len(backups) == 1
    assert os.stat(backups[0]).st_mode & 0o777 == 0o600


def test_refuses_persistent_key(tmp_path, run_python, write_file):
    vault_bin, vault, policy, template, backup = setup(tmp_path, write_file)
    before = vault.read_bytes()
    result = run_python(
        "set_vault_secret.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--template",
        template,
        "--keys",
        "vault_encryption_key",
        "--stdin-json",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )
    # stdin is empty -> JSON parse error, but the persistent guard runs first.
    assert result.returncode == 1
    assert "refusing make set for persistent key" in result.stderr
    assert vault.read_bytes() == before
    assert not backup.exists()


def test_refuses_unknown_key(tmp_path, run_python, write_file):
    vault_bin, vault, policy, template, backup = setup(tmp_path, write_file)
    result = run_python(
        "set_vault_secret.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--template",
        template,
        "--keys",
        "vault_missing",
        "--stdin-json",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )
    assert result.returncode == 1
    assert "unknown vault key" in result.stderr


def test_refuses_manual_set_key(tmp_path, run_python, write_file):
    vault_bin, vault, policy, template, backup = setup(tmp_path, write_file)
    before = vault.read_bytes()
    result = run_python(
        "set_vault_secret.py",
        vault,
        "--policy",
        policy,
        "--backup-dir",
        backup,
        "--template",
        template,
        "--keys",
        "vault_manual_key",
        "--stdin-json",
        env={"ANSIBLE_VAULT_BIN": str(vault_bin)},
    )
    assert result.returncode == 1
    assert "set: manual" in result.stderr
    assert vault.read_bytes() == before


def test_pam_key_requires_independent_bootstrap_fallback(tmp_path, write_file):
    vault_bin, vault, policy, template, backup = setup(tmp_path, write_file)
    before = vault.read_bytes()
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "set_vault_secret.py")
    inventory = write_file(
        "hosts.yml",
        "all:\n  hosts:\n    host-1:\n      users:\n        admin:\n          username: admin\n",
    )
    result = subprocess.run(
        [
            sys.executable,
            script,
            str(vault),
            "--policy",
            str(policy),
            "--backup-dir",
            str(backup),
            "--template",
            str(template),
            "--host",
            "host-1",
            "--inventory",
            str(inventory),
            "--keys",
            "vault_user_admin_pam_password",
            "--stdin-json",
        ],
        input='{"vault_user_admin_pam_password":"pam-new-secret"}',
        capture_output=True,
        text=True,
        env={**os.environ, "ANSIBLE_VAULT_BIN": str(vault_bin)},
        timeout=60,
    )
    assert result.returncode == 1
    assert "independent bootstrap path" in result.stderr
    assert vault.read_bytes() == before


def test_pam_key_with_key_fallback_applies_and_prints_shadow_verify(tmp_path, write_file):
    vault_bin, vault, policy, template, backup = setup(tmp_path, write_file)
    applied = tmp_path / "applied"
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "set_vault_secret.py")
    inventory = write_file(
        "hosts-key.yml",
        "all:\n  hosts:\n    host-1:\n      users:\n        iac:\n          ssh:\n            private_key: /tmp/id_ed25519\n",
    )
    result = subprocess.run(
        [
            sys.executable,
            script,
            str(vault),
            "--policy",
            str(policy),
            "--backup-dir",
            str(backup),
            "--template",
            str(template),
            "--host",
            "host-1",
            "--inventory",
            str(inventory),
            "--keys",
            "vault_user_admin_pam_password",
            "--stdin-json",
            "--apply",
            f"touch {applied}",
        ],
        input='{"vault_user_admin_pam_password":"pam-new-secret"}',
        capture_output=True,
        text=True,
        env={**os.environ, "ANSIBLE_VAULT_BIN": str(vault_bin)},
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "shadow hash verified during apply: vault_user_admin_pam_password" in result.stdout
    assert applied.exists()

def test_pam_key_accepts_admin_key_fallback(tmp_path, write_file):
    vault_bin, vault, policy, template, backup = setup(tmp_path, write_file)
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "set_vault_secret.py")
    inventory = write_file(
        "hosts-admin-key.yml",
        "all:\n  hosts:\n    host-1:\n      users:\n        admin:\n          username: operator\n          ssh:\n            private_key: /tmp/id_ed25519_admin\n",
    )
    result = subprocess.run(
        [
            sys.executable,
            script,
            str(vault),
            "--policy",
            str(policy),
            "--backup-dir",
            str(backup),
            "--template",
            str(template),
            "--host",
            "host-1",
            "--inventory",
            str(inventory),
            "--keys",
            "vault_user_admin_pam_password",
            "--stdin-json",
        ],
        input='{"vault_user_admin_pam_password":"pam-new-secret"}',
        capture_output=True,
        text=True,
        env={**os.environ, "ANSIBLE_VAULT_BIN": str(vault_bin)},
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "updated vault keys: vault_user_admin_pam_password" in result.stdout
