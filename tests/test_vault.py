"""Coverage for ``scripts/vault.py``.

The helper imports ansible.parsing.vault, so the tests run it with the
ansible-core interpreter (skipped when it is absent) and a throwaway password
file; no real vault is touched.
"""
from __future__ import annotations

import stat

PLAINTEXT = '---\nvault_zeta: "z"\nvault_alpha: "a"\n'


def test_encrypt_writes_an_encrypted_vault_with_mode_0600(
    run_ansible_python, vault_env, write_file
):
    path = write_file("vault.yml", PLAINTEXT, mode=0o644)

    result = run_ansible_python("vault.py", "encrypt", path, env=vault_env)

    assert result.returncode == 0, result.stderr
    assert path.read_bytes().startswith(b"$ANSIBLE_VAULT")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_view_prints_the_plaintext(run_ansible_python, vault_env, encrypted_vault):
    path = encrypted_vault(PLAINTEXT)

    result = run_ansible_python("vault.py", "view", path, env=vault_env)

    assert result.returncode == 0, result.stderr
    assert result.stdout == PLAINTEXT


def test_encrypt_refuses_an_already_encrypted_vault(
    run_ansible_python, vault_env, encrypted_vault
):
    path = encrypted_vault(PLAINTEXT)
    before = path.read_bytes()

    result = run_ansible_python("vault.py", "encrypt", path, env=vault_env)

    assert result.returncode == 1
    assert "already encrypted" in result.stderr
    assert path.read_bytes() == before


def test_view_with_the_wrong_password_fails_cleanly(
    run_ansible_python, vault_env, encrypted_vault, write_file
):
    path = encrypted_vault(PLAINTEXT)
    wrong = write_file("wrong-password", "not-the-password\n", mode=0o600)

    result = run_ansible_python(
        "vault.py",
        "view",
        path,
        env={"ANSIBLE_VAULT_PASSWORD_FILE": str(wrong)},
    )

    assert result.returncode == 1
    assert "could not decrypt" in result.stderr
    assert "vault_zeta" not in result.stdout


def test_missing_password_file_fails_cleanly(
    tmp_path, run_ansible_python, vault_env, encrypted_vault
):
    path = encrypted_vault(PLAINTEXT)

    result = run_ansible_python(
        "vault.py",
        "view",
        path,
        env={"ANSIBLE_VAULT_PASSWORD_FILE": str(tmp_path / "absent")},
    )

    assert result.returncode == 1
    assert "vault password file not found" in result.stderr


def test_view_of_a_missing_file_fails_cleanly(tmp_path, run_ansible_python, vault_env):
    result = run_ansible_python("vault.py", "view", tmp_path / "absent.yml", env=vault_env)

    assert result.returncode == 1
    assert "could not decrypt" in result.stderr
