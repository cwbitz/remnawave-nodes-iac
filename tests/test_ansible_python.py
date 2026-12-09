"""Coverage for ``scripts/ansible-python.sh``.

The script resolves the interpreter of the installed ansible-core from the
shebang of an ansible binary; the tests provide fake binaries and a restricted
PATH, so no real ansible install is involved.
"""
from __future__ import annotations

import stat


def make_executable(path, body="#!/bin/sh\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def env_for(bin_dir, **extra):
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin"}
    env.update(extra)
    return env


def fake_python(bin_dir, name="python-with-ansible"):
    return make_executable(bin_dir / name)


def fake_ansible_binary(directory, interpreter, flags=" -E"):
    return make_executable(
        directory / "ansible-playbook", f"#!{interpreter}{flags}\n"
    )


def test_reads_the_interpreter_from_the_ansible_shebang(run_shell, tmp_path):
    bin_dir = tmp_path / "bin"
    interpreter = fake_python(bin_dir)
    fake_ansible_binary(bin_dir, interpreter)

    result = run_shell("ansible-python.sh", env=env_for(bin_dir))

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(interpreter)


def test_strips_a_shebang_flag(run_shell, tmp_path):
    bin_dir = tmp_path / "bin"
    interpreter = fake_python(bin_dir)
    fake_ansible_binary(bin_dir, interpreter, flags=" -E -s")

    result = run_shell("ansible-python.sh", env=env_for(bin_dir))

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(interpreter)


def test_prefers_the_binary_that_mise_resolves(run_shell, tmp_path):
    bin_dir = tmp_path / "bin"
    interpreter = fake_python(bin_dir)
    real_ansible = fake_ansible_binary(tmp_path / "real", interpreter)
    # The binary on PATH is broken; mise points at the working install.
    fake_ansible_binary(bin_dir, "/nonexistent/python")
    make_executable(
        bin_dir / "mise",
        '#!/bin/sh\n[ "$1" = which ] && printf "%s\\n" "$FAKE_MISE_PATH"\n',
    )

    result = run_shell(
        "ansible-python.sh",
        env=env_for(bin_dir, FAKE_MISE_PATH=str(real_ansible)),
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(interpreter)


def test_ignores_a_binary_without_a_shebang(run_shell, tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_python(bin_dir, "python3")
    binary = bin_dir / "ansible-playbook"
    binary.write_bytes(b"\x7fELF")
    binary.chmod(binary.stat().st_mode | stat.S_IXUSR)

    result = run_shell("ansible-python.sh", env=env_for(bin_dir))

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(bin_dir / "python3")


def test_falls_back_to_python3_when_ansible_is_absent(run_shell, tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_python(bin_dir, "python3")

    result = run_shell("ansible-python.sh", env=env_for(bin_dir))

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == str(bin_dir / "python3")
