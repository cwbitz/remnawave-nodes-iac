"""Coverage for ``scripts/edit_vault.py``.

The helper imports ansible.parsing.vault, so the tests run it with the
ansible-core interpreter (skipped when it is absent) and a throwaway password
file; no real vault is touched.
"""
from __future__ import annotations

import stat

EDIT_WITH_TEXT = """#!/bin/sh
printf '%s' "$FAKE_EDIT_TEXT" > "$1"
"""

EDIT_AND_TOUCH_VAULT = """#!/bin/sh
printf '%s' "$FAKE_EDIT_TEXT" > "$1"
printf 'vault_written_by_a_deploy: "x"\\n' >> "$FAKE_VAULT_PATH"
"""

EDIT_FAILS = """#!/bin/sh
printf '%s' "$FAKE_EDIT_TEXT" > "$1"
exit 3
"""

VAULT_TEXT = '---\nvault_zeta: "z"\nvault_alpha: "a"\n'


def make_executable(path):
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_saves_sorted_vault_and_keeps_mode(
    tmp_path, run_ansible_python, vault_env, encrypted_vault, write_file
):
    editor = make_executable(write_file("fake-editor", EDIT_WITH_TEXT))
    path = encrypted_vault(VAULT_TEXT)
    edited = VAULT_TEXT + 'vault_middle: "m"\n'

    result = run_ansible_python(
        "edit_vault.py",
        path,
        "--editor",
        editor,
        env={**vault_env, "TMPDIR": str(tmp_path), "FAKE_EDIT_TEXT": edited},
    )

    assert result.returncode == 0, result.stderr
    assert path.read_bytes().startswith(b"$ANSIBLE_VAULT")
    viewed = run_ansible_python("vault.py", "view", path, env=vault_env)
    assert viewed.stdout == '---\nvault_alpha: "a"\nvault_middle: "m"\nvault_zeta: "z"\n'
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert not list(tmp_path.glob("vault-edit-*")), "the plaintext copy must be removed"


def test_unchanged_edit_leaves_the_vault_untouched(
    run_ansible_python, vault_env, encrypted_vault, write_file
):
    editor = make_executable(write_file("fake-editor", EDIT_WITH_TEXT))
    path = encrypted_vault(VAULT_TEXT)
    before = path.read_bytes()

    result = run_ansible_python(
        "edit_vault.py",
        path,
        "--editor",
        editor,
        env={**vault_env, "FAKE_EDIT_TEXT": VAULT_TEXT},
    )

    assert result.returncode == 0, result.stderr
    assert "No changes" in result.stdout
    assert path.read_bytes() == before


def test_refuses_a_save_when_the_vault_changed_while_editing(
    tmp_path, run_ansible_python, vault_env, encrypted_vault, write_file
):
    editor = make_executable(write_file("fake-editor", EDIT_AND_TOUCH_VAULT))
    path = encrypted_vault(VAULT_TEXT)
    edited = VAULT_TEXT + 'vault_new: "n"\n'

    result = run_ansible_python(
        "edit_vault.py",
        path,
        "--editor",
        editor,
        env={
            **vault_env,
            "TMPDIR": str(tmp_path),
            "FAKE_EDIT_TEXT": edited,
            "FAKE_VAULT_PATH": str(path),
        },
    )

    assert result.returncode == 1
    assert "changed while you were editing" in result.stderr
    # The externally written vault is untouched, and the edit is kept for merging.
    assert path.read_text().endswith('vault_written_by_a_deploy: "x"\n')
    kept = [line.rsplit(" ", 1)[-1] for line in result.stderr.splitlines() if "kept at" in line]
    assert kept, result.stderr
    assert "vault_new" in open(kept[0], encoding="utf-8").read()


def test_editor_failure_aborts_without_writing(
    run_ansible_python, vault_env, encrypted_vault, write_file
):
    editor = make_executable(write_file("fake-editor", EDIT_FAILS))
    path = encrypted_vault(VAULT_TEXT)
    before = path.read_bytes()

    result = run_ansible_python(
        "edit_vault.py",
        path,
        "--editor",
        editor,
        env={**vault_env, "FAKE_EDIT_TEXT": VAULT_TEXT + 'vault_new: "n"\n'},
    )

    assert result.returncode == 3
    assert "the editor exited with status 3" in result.stderr
    assert path.read_bytes() == before


def test_editor_from_environment(run_ansible_python, vault_env, encrypted_vault, write_file):
    editor = make_executable(write_file("fake-editor", EDIT_WITH_TEXT))
    path = encrypted_vault(VAULT_TEXT)

    result = run_ansible_python(
        "edit_vault.py",
        path,
        env={
            **vault_env,
            "EDITOR": str(editor),
            "FAKE_EDIT_TEXT": VAULT_TEXT + 'vault_new: "n"\n',
        },
    )

    assert result.returncode == 0, result.stderr
    viewed = run_ansible_python("vault.py", "view", path, env=vault_env)
    assert "vault_new" in viewed.stdout


def test_refuses_an_empty_edit(
    run_ansible_python, vault_env, encrypted_vault, write_file
):
    editor = make_executable(write_file("fake-editor", EDIT_WITH_TEXT))
    path = encrypted_vault(VAULT_TEXT)
    before = path.read_bytes()

    result = run_ansible_python(
        "edit_vault.py",
        path,
        "--editor",
        editor,
        env={**vault_env, "FAKE_EDIT_TEXT": ""},
    )

    assert result.returncode == 1
    assert "no top-level keys" in result.stderr
    assert path.read_bytes() == before


def test_refuses_a_plaintext_file(run_ansible_python, vault_env, write_file):
    path = write_file("vault.yml", VAULT_TEXT, mode=0o600)

    result = run_ansible_python("edit_vault.py", path, env=vault_env)

    assert result.returncode == 1
    assert "not an encrypted vault" in result.stderr
    assert path.read_text() == VAULT_TEXT


def test_missing_vault_is_a_usage_error(tmp_path, run_ansible_python, vault_env):
    result = run_ansible_python("edit_vault.py", tmp_path / "absent.yml", env=vault_env)

    assert result.returncode == 2
    assert "no such vault file" in result.stderr
