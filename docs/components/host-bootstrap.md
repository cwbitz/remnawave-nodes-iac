# Host bootstrap

`playbooks/bootstrap.yml` (`make deploy [HOST=]`) — mandatory first-deploy host
setup run by `make deploy` before `playbooks/site.yml` (never part of `site.yml`
itself); mirror and tuning knobs are opt-in. It targets one host at a time.

## What it does

1. **Probes the SSH identities** `[iac, root, admin]` (key first, then password)
   and uses the first that can escalate: `iac` is proven with `sudo -n`, `root`
   needs no escalation, and `admin` is proven with password sudo (`sudo -S`)
   using `vault_user_admin_pam_password` (login key from
   `users.admin.ssh.private_key`). A host key that does not match `known_hosts`
   is reported as such (verify the fingerprint, then `FORCE=1` or
   `make hostkeys FORCE=1`) instead of as a credential failure.
2. **Creates/repairs the `iac` automation account** (`uid`/`gid` 6000 by default,
   group `iac`) with NOPASSWD sudo in `/etc/sudoers.d/iac`, unless it already
   connected as `iac`. Key mode is selected by
   `users.iac.ssh.public_key`; password mode hashes with a per-account random
   salt and applies `update_password=on_create`, so re-runs are idempotent and a
   host-side rotation is preserved. If sshd disables password auth, password
   login fails (sshd config is out of scope).
3. **Ensures Docker Engine + the Compose v2 plugin** through the shared
   `helpers/install_docker` task (Docker's official install script,
   `https://get.docker.com`). `install_docker: false` skips the install and fails
   with guidance when Docker is missing. The bootstrap, Docker install and
   monitoring slices render `/etc/apt/apt.conf.d/99-lock-timeout` (apt waits up
   to `apt_lock_timeout` seconds for a lock held by unattended-upgrades) and
   ensure the APT package cache is usable: a corrupted cached index that `apt`
   still reports as a hit is cleared and re-downloaded.
4. **Optionally sets the clock and mirrors** (each a no-op unless set):
   `timezone` (an existing IANA zone; symlinked zoneinfo entries such as `UTC`
   are followed), `mirrors.apt` (the Debian suite root, ending in `/debian`; the
   security suite derives from it) and `mirrors.docker_registry`. The mirror
   replaces the distro sources: every distro definition
   (`/etc/apt/sources.list`, plus the `*.list` / `*.sources` entries in
   `/etc/apt/sources.list.d` signed by the Debian or Ubuntu archive keyring — the
   deb822 layout Debian 13 ships) is backed up once as `<file>.bak.bootstrap` and
   then disabled; third-party repositories keep their own definitions. The mirror
   is rendered to `/etc/apt/sources.list.d/remnawave-mirror.list`.
5. **Authorizes configured SSH public keys** (`users.<id>.ssh.public_key` in the
   host's `main.yml`; only the configured admin account is included when
   `users.admin.username` is true).
6. **Optionally enforces the kernel IPv6 switches** (`ipv6_enable`, default
   `false`): writes `net.ipv6.conf.all.disable_ipv6=0`,
   `net.ipv6.conf.default.disable_ipv6=0`,
   `net.ipv6.conf.<default interface>.disable_ipv6=0` and
   `net.ipv6.bindv6only=0` to `/etc/sysctl.d/99-remnawave-ipv6.conf`, applies
   them, and fails when the kernel cannot honour them (see *IPv6*).

## IPv6

The Panel's config profile serves both families from one listener
(`"listen": "::"`), so a node that must carry IPv6 needs three independent
pieces, each owned by a different layer:

| Piece | Owner | Fails how |
|---|---|---|
| Kernel IPv6 enabled and `net.ipv6.bindv6only=0` | this project (`ipv6_enable`) | Xray cannot bind `::` (node offline) when IPv6 is off; with `bindv6only=1` the listener silently accepts IPv6 only, so every IPv4 client is lost |
| `"listen": "::"` in the config profile | `docker-stack-iac` (Panel) | the inbounds stay IPv4-only |
| A reachable address (A/AAAA or an IPv6 literal) | the operator's DNS / Panel host | clients never try the family |

`ipv6_enable: true` makes the host side declarative and gated: the run fails
with an actionable message when the kernel has no IPv6 support or booted with
`ipv6.disable=1` on the cmdline (that one needs a reboot, which the role never
triggers). With the knob `false` the host is left untouched; the run only warns
when `bindv6only` is non-zero, because a `::` profile would then drop IPv4
clients.

Enabling the kernel stack does not give the node an IPv6 address or make it carry
IPv6 destinations; that is the operator's provider block plus the Panel/DNS
configuration.

## Identity wiring

The `users.root` / `users.iac` / `users.admin` identities are configured per host
in `inventory/host_vars/<host>/main.yml`; the vault schema is
`inventory/host_vars/example/vault.yml.example`.

For `iac`, roles/users preflight requires both `users.iac.ssh.public_key` and
`users.iac.ssh.private_key` paths to be set; `vault_user_iac_pam_password` is
still applied as the account's PAM password (generated when empty). Root needs a
private-key path or `vault_user_root_pam_password`.

`users.admin.username is set` additionally creates the optional human `admin`
account (console login + sudo), which always gets a password plus any configured
key.

## Platform

Debian-family Linux. Automatic Docker install is Debian-only; non-Debian is
best-effort (install Docker yourself and re-run). CrowdSec `1.8.3` comes from the
pinned packagecloud **bookworm** repository and the nftables firewall bouncer
`crowdsec-firewall-bouncer-nftables=0.0.38` is installed from the configured
Debian repositories (`roles/monitoring/vars/main.yml`).

## See also

`playbooks/bootstrap.yml` (the flow and inline comments) and `docs/RUNBOOK.md` §0.
