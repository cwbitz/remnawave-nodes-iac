from pathlib import Path


def test_bootstrap_probe_includes_admin_fallback():
    text = (Path(__file__).resolve().parents[1] / "playbooks" / "bootstrap.yml").read_text()
    assert "probe_identities: ['iac', 'root', 'admin']" in text
    assert 'remote="sudo -S -p \'\' true"' in text
    assert "users.admin.ssh.private_key" in text
    assert "vault_user_admin_pam_password" in text
