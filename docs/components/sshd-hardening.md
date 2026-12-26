# SSH hardening

`roles/sshd/` — SSH administration for the Node host, applied as a drop-in
under `/etc/ssh/sshd_config.d/` (`00-sshd-hardening.conf`). Reached via
`make deploy TAGS=sshd` or `playbooks/site.yml`. Debian-family only.

## Why

A node is a public VPS: `roles/firewall` deliberately keeps SSH reachable from the
internet (CrowdSec's bouncer handles the brute force), and stock Debian images let
**root log in with a password**. `playbooks/bootstrap.yml` never touches
`sshd_config`, so the node stack owns the SSH policy after bootstrap.

The role is applied by `playbooks/site.yml` on every deploy. It closes password
login by default (`sshd.password_authentication: false`,
`sshd.kbd_interactive_authentication: false`) and pins the root-login policy.
That is safe because it refuses to run unless a keyed login survives it: the
`iac` automation account's key (`users.iac.ssh.public_key`/`private_key`), or
root's key (`users.root.ssh.public_key` with `sshd.permit_root_login:
prohibit-password`).

## How

The drop-in closes password login on **every** path by default, and pins the
root-login policy:

| Directive | Value | Why |
|---|---|---|
| `PubkeyAuthentication` | `yes` | the only remaining login method |
| `PasswordAuthentication` | `no` \| `yes` | `sshd.password_authentication` (default `no`) |
| `KbdInteractiveAuthentication` | `no` \| `yes` | `sshd.kbd_interactive_authentication` (default `no`); PAM keyboard-interactive otherwise still accepts a password |
| `PermitEmptyPasswords` | `no` | unchanged default, pinned explicitly |
| `PermitRootLogin` | `no` \| `prohibit-password` | `sshd.permit_root_login`: `no` disables root SSH, `prohibit-password` keeps it by key only |

A drop-in is used so the provider's cloud-init config and the operator's
`sshd_config` are never edited. The file is named `00-` because sshd keeps the
**first** value obtained for a keyword and the main `sshd_config` `Include`s the
drop-in directory — `00-` therefore wins over a provider drop-in such as
`50-cloud-init.conf`. That ordering is not assumed: the role asserts the
**effective** configuration with `sshd -T` and rolls back if it did not take.

## Safety

Hardening is the one change here that can take the host away from its operator, so
the role verifies instead of trusting:

1. **Preconditions** — when password login is closed, a keyed login must
   survive: the `iac` identity's public key, or root's when
   `sshd.permit_root_login` allows it (else nothing runs). With
   `sshd.password_authentication: true` the key probe is skipped.
2. **Before loading** — the rendered drop-in is validated with `sshd -t`; a bad
   file fails while the running sshd still serves the previous configuration.
3. **After loading** — the effective configuration is asserted with `sshd -T`
   (`pubkeyauthentication yes`, the configured password/keyboard-interactive/
   root values), which catches a pre-existing drop-in that wins the
   first-obtained-value rule.
4. **Then the login is re-proven** — a fresh, key-only (`BatchMode`,
   `PreferredAuthentications=publickey`) connection as the chosen identity
   (`iac`, or root) from the control node must succeed when password login is
   closed. The probe runs as the control-node operator (`ansible_become: false`
   on the delegated task), not as root.

Any failure at 2–4 triggers the `rescue`: the drop-in is restored to its previous
state (or removed when there was none), sshd is reloaded, and the run fails
loudly. A locked-out host is therefore a failed run, not a silent state.

## Configuration

Operator knobs live in `inventory/host_vars/<host>/main.yml` (see
`host_vars/example/main.yml`):

- `sshd.password_authentication` — allow SSH password authentication (default
  `false`).
- `sshd.kbd_interactive_authentication` — allow PAM keyboard-interactive
  authentication (default `false`).
- `sshd.permit_root_login` — root-login policy, default `no`: `no` disables root
  SSH, `prohibit-password` keeps it reachable by public key only.

`iac` (public key) is the default SSH identity; with
`sshd.permit_root_login: prohibit-password` root's key is a valid identity too,
while `no` leaves root the provider console and `sudo` only. The bootstrap still
authorizes root's public key when supplied, so it is simply unused when root SSH
is off. The optional human `admin` account (`users.admin`) is created by the
bootstrap/users roles; its authorized SSH key follows
`users.admin.ssh.public_key`, and `users.admin.ssh.private_key` lets the
bootstrap probe use it as the last-resort fallback (with
`vault_user_admin_pam_password` for password sudo).

## Recovery and rollback

The escape hatch is the provider console (the OS login is unaffected by sshd). On
a host whose key material was lost, recover from the console and re-open the
password path:

```bash
rm /etc/ssh/sshd_config.d/00-sshd-hardening.conf
systemctl reload ssh
```

Then set `sshd.password_authentication: true` in the host's `main.yml` so a
later deploy keeps password login, fix the key (`make agent-load` when OpenSSH
refuses a WSL `/mnt/c` key), and remove the setting again once a keyed login is
verified.

## Gotchas

- The key OpenSSH refuses is a real failure mode here: keys under `/mnt/c` (WSL)
  are often world-readable, and OpenSSH rejects them. The role proves the login
  with the normal `ssh` client, so it fails (and reverts) rather than trusting the
  configured path.
- The `[iac, root, admin]` probe in `playbooks/bootstrap.yml` loses its SSH
  password fallback once hardening is on: at least one of the `iac`, root or
  admin explicit/agent keys must be in place first (root only when
  `sshd.permit_root_login` allows it; admin still needs its password for sudo).
- A client with no key configured sees `Permission denied (publickey)` — not a
  password prompt — while password authentication is off.
- sshd is reloaded (`SIGHUP`), never restarted mid-run: the session the deploy is
  using survives.

## See also

`docs/components/host-bootstrap.md` (the service account and key wiring),
[`firewall.md`](firewall.md) (SSH stays open to the internet),
[`RUNBOOK.md`](../RUNBOOK.md) (deploy, verify, rollback).
