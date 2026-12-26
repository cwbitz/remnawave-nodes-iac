# Runbook

Operational procedures for the Remnawave proxy Nodes. See `README.md` for the
overview, `docs/components/` for component design notes, and `AGENTS.md` for
conventions and gotchas.

## 0. Prerequisites (once)

- A fresh **Debian 13** VPS, SSH-reachable as `root` (only `root` is needed to
  start). No Docker and no prior system update required.
- Control node: ansible-core (pinned), Python 3, `openssl`, and the Galaxy
  collections: `make install`.
- A host entry: `make prep HOST=<hostname> IP=<management-ip>` —
  scaffolds `host_vars/<host>/` (encrypting `vault.yml`) and adds the host to
  `inventory/hosts.yml` as `ansible_host` (`PORT=` sets `ansible_port`); HOST
  defaults to the single inventory host, else `remnanode-1`. Without `IP` the
  entry keeps the `CHANGE_ME_HOST_IP` placeholder that the site preflight
  rejects.
- Non-secret settings go in `inventory/host_vars/<host>/main.yml`
  (`remnanode_node_port`, `netbird.management_url`, `users.*.ssh` key paths, ...);
  the vault holds the account passwords, `vault_netbird_setup_key` and the
  Remnawave node secret `vault_remnanode_secret_key` (copied from the Panel's
  node). Edit the vault with `make edit HOST=<host>`.
- The bootstrap part of `make deploy` probes `[iac, root, admin]`, creates/repairs the
  non-root `iac` service account and authorizes its key on first run; subsequent
  deploys connect as `iac` (unless `allow_root_login=true`).
- SSH administration is managed by `roles/sshd` on every `site.yml` run
  (`sshd.password_authentication: false`, `sshd.kbd_interactive_authentication:
  false`, `sshd.permit_root_login: "no"` by default). It requires a keyed login
  that survives hardening (`users.iac.ssh.public_key` and `private_key`, or a
  root key with `sshd.permit_root_login: prohibit-password`) and proves that
  login before keeping the drop-in. Keep password login open deliberately with
  `sshd.password_authentication: true`; see §4c.
- The vault password file is auto-created by the make targets
  (`~/.config/projects/remnawave-nodes-iac/ansible_vault_password`); keep it safe.

## 1. Create the node in the Panel

1. In the Remnawave Panel: **Nodes → Management**, add the node (name, address,
   `Node Port`).
2. Click **Copy docker-compose.yml**.
3. Write `NODE_PORT` into `main.yml` as `remnanode_node_port` and `SECRET_KEY`
   into `vault.yml` as `vault_remnanode_secret_key`. The rest of the
   file is already the committed template.
4. Keep `NODE_PORT` **off the public internet** — the Panel reaches the node over
   the NetBird overlay (`docs/components/panel-contract.md`). Enable
   `firewall.enable` so `roles/firewall` drops it, keep the SSH/admin port
   (22 by default) in `firewall.public_tcp_ports`, and declare the Xray inbounds
   the Panel pushes so public proxy ports stay open.

## 2. Deploy

```bash
make deploy  # first run only: create the iac account + Docker
make dry-run         # dry run (--check --diff)
make deploy          # bootstrap every node, then deploy the node stack
```

`make lint` (syntax checks, `ansible-lint`, linters, knob contract and audits)
is an internal CI check, hidden from `make help`; helper unit tests are the
separate `make test`.

Hosts marked `is_test_host: true` are skipped by `make deploy`/`dry-run` unless
named explicitly with `HOST=<name>`.

Focused tags: `monitoring`, `agent`, `firewall`, `users`, `sshd`, `remnanode`
(`make deploy TAGS=remnanode`).

`make deploy` runs `playbooks/bootstrap.yml` once per host in the `remnanodes`
group (service account + Docker, in inventory order, stopping at the first
failure; `HOST=<name>` limits it to that node), then `playbooks/site.yml` (overlay
join + monitoring, then the Remnawave Node).

Verify:

```bash
ansible -i inventory/hosts.yml remnanodes -m ansible.builtin.ping
ssh <host> 'cd /opt/remnanode && docker compose ps'
ssh <host> 'docker logs --tail=50 remnanode'
ssh <host> 'ip -4 -o addr show wt0'          # overlay peer address
ssh <host> 'ss -lntp | grep <NODE_PORT>'     # node listening for the Panel
ssh <host> 'nft list table inet basefw'      # the base firewall ruleset
ssh <host> 'systemctl is-active firewall'
```

In the Panel, the node should turn **healthy/connected** after the first config
push.

## 3. Day-2 changes

- Edit `inventory/host_vars/<host>/main.yml` (non-secret) or the vault (secret),
  then `make deploy`.
- Image versions live in `roles/remnanode/vars/main.yml`,
  `roles/agent/vars/main.yml`, `roles/monitoring/vars/main.yml`
  (Renovate-tracked); `remnanode_version` is pinned to a version tag, never
  `latest`.
- Never edit rendered files under `/opt/remnanode` or `/opt/netbird-agent` on the
  host — rendering is the source of truth.

## 4. Overlay and monitoring

```bash
make agent        # join/resync the NetBird overlay
make monitoring   # overlay + node_exporter + CrowdSec + firewall bouncer
```

- The overlay setup key is `vault_netbird_setup_key`; its auto-group decides what
  the central observability stack discovers.
- The exporters bind the overlay address (node_exporter `:9100`; CrowdSec
  metrics `:6060` and LAPI `:8080`). With
  `monitoring.alloy.prometheus_remote_write_url` set, Alloy scrapes them locally
  and remote-writes to the sibling `docker-stack-iac` Prometheus; nothing scrapes
  the node from outside.
- node_exporter has no listen knob: the overlay address is the only listener, and
  a systemd drop-in
  (`/etc/systemd/system/prometheus-node-exporter.service.d/10-overlay-wait.conf`)
  waits for the overlay at boot (the agent container creates it after systemd
  started the unit).
- With `monitoring.alloy.enable`, `monitoring.alloy.verify_push: true` reads
  Alloy's counters after the stack is up and fails when no new sample was
  acknowledged within ~90s or a write was dropped while the check ran. On a
  disposable node set `monitoring.alloy.verify_receiver.mode: ack` (leave both
  URL knobs empty) to run a loopback-only acknowledging receiver and verify the
  pipeline without the central stack. Details:
  `docs/components/monitoring-security.md`.
- Details: `docs/components/netbird-overlay.md` and
  `docs/components/monitoring-security.md`.

## 4b. Host firewall

```bash
make deploy TAGS=firewall   # apply the default-deny inbound firewall only
```

- With `firewall.enable: true`, `roles/firewall` keeps `NODE_PORT` (and
  everything else) off the public internet: only the overlay, the WireGuard UDP
  port and the declared public ports (the SSH/admin port and the Xray inbounds)
  are reachable. Details: `docs/components/firewall.md`.
- When the Panel pushes an Xray inbound on a public port, declare it in
  `firewall.public_tcp_ports` (or `firewall.public_udp_ports`) in the host's `main.yml`
  and re-run; otherwise the proxy is unreachable from clients.

## 4c. SSH hardening

```bash
make deploy TAGS=sshd   # key-only SSH (roles/sshd)
```

- The role proves a key-only login works and rolls itself back (failing the
  run) when it does not. It needs a keyed login configured under `users` that
  survives hardening: `users.iac.ssh.public_key`/`private_key`, or root's key
  with `sshd.permit_root_login: prohibit-password`. Details:
  [`docs/components/sshd-hardening.md`](components/sshd-hardening.md).
- Password logins (including root's) are closed by default; the policies are
  `sshd.password_authentication` and `sshd.kbd_interactive_authentication`
  (both `false` by default) and `sshd.permit_root_login` (`no` disables root
  SSH, `prohibit-password` keeps it by key only). `iac` with its key is the
  default SSH identity; the OS/console login (root + `sudo`) is unaffected.
- Rollback (or recovery when the key material is lost): from the provider console
  `rm /etc/ssh/sshd_config.d/00-sshd-hardening.conf && systemctl reload ssh`,
  then set `sshd.password_authentication: true` in the host's `main.yml` (or
  fix the key in `users.*.ssh`), and re-run.

## 5. Upgrade and rollback

- **Apply image updates**: `make update [HOST=<name>]` compares every pinned
  container image in the role vars against the newest stable upstream tag of the
  same shape (Docker Hub / GHCR), prints the planned updates and a consequences
  warning, and only proceeds when you confirm `y` at the `N/y` prompt. It
  rewrites the pinned version variables, then runs `make deploy`. Containers are
  recreated and a node can briefly drop proxy connections or be unreachable
  from the Panel; new upstream images may contain breaking changes and the
  update has no automatic rollback. Review the upstream release notes and run
  it in a maintenance window with a recovery path. If the deploy fails, restore
  the pins (`git diff`, then revert them) and re-run.
- **Node upgrade**: let Renovate bump `/…/remnanode_version` (or edit it), then
  `make deploy TAGS=remnanode`.
- **Version rollback**: set the previous tag and re-run the deploy.
- **Full node rebuild**: re-run `make prep`/`make edit`, or on an
  already-scaffolded host recreate the container with `make deploy`.
- **Config rollback**: `git revert` or edit the per-host vars, then `make deploy`.
- **SSH hardening rollback**: `rm /etc/ssh/sshd_config.d/00-sshd-hardening.conf
  && systemctl reload ssh` (provider console), then set
  `sshd.password_authentication: true` and re-run.

## 6. Troubleshooting

| Symptom | Check / action |
|---|---|
| Panel shows the node offline | `ss -lntp | grep <NODE_PORT>` on the host; the Panel can reach the node's IP:NODE_PORT; `vault_remnanode_secret_key` matches the Panel's node; `docker logs remnanode`. |
| Node container restarts | `docker logs remnanode`; confirm `NODE_PORT`/`SECRET_KEY` are correct and unchanged. |
| Overlay peer has no `wt0` address | Valid `vault_netbird_setup_key` and `netbird.management_url` (main.yml); `docker logs netbird`. A changed management URL needs a fresh key + reset `netbird_config` volume. |
| Central Prometheus shows the node down | The peer joined with a group the observability stack discovers (`endpoint`); overlay up; `curl -s <overlay-ip>:9100/metrics` from another peer. |
| `verify_push` fails: Alloy acknowledged no new sample | The receiver rejected or never answered the write. Check `docker logs alloy`, then POST `<prometheus_remote_write_url>/api/v1/write` and `<loki_push_url>/loki/api/v1/push` from the node: both must return 2xx (the knobs take base URLs; the role appends the path). On a disposable node set `monitoring.alloy.verify_receiver.mode: ack` and leave both URL knobs empty so the role runs the acknowledging receiver itself. |
| node-exporter panels show "No data" although the target is up | The push cadence is too slow for the dashboards' 60s `rate()` windows: keep `monitoring.alloy.scrape_interval` at 15s (30s works, 60s yields a single sample per window). Check with `count_over_time(node_load1{instance="<host>"}[5m])` (≈20 points at 15s) and re-run `make monitoring`. |
| `make deploy` refuses root | Expected: the bootstrap half of `make deploy` runs as root and creates the `iac` account, then the node stack is deployed as `iac` (and refuses a root connection unless overridden); configure `users.iac.ssh.public_key`/`private_key` in `main.yml` (or set `allow_root_login=true`). |
| SSH refuses the private key (`UNPROTECTED PRIVATE KEY FILE`, `are too open`) | The shared `scripts/run-with-ssh-agent.sh` starts the pinned Keychain agent, loads the vault keys and retries once. If it still fails, check the `users.<id>.ssh.private_key` paths and run `make agent-load`. |
| `make deploy TAGS=sshd` failed and the host kept its previous login policy | Expected: the role reverted `/etc/ssh/sshd_config.d/00-sshd-hardening.conf` and failed. Read the task that failed (the key-only login probe is the usual one): the `iac` key must be authorized by `make deploy` and accepted by OpenSSH (`make agent-load` for a `/mnt/c` key). |
| No usable SSH login after hardening | Recover from the provider console: `rm /etc/ssh/sshd_config.d/00-sshd-hardening.conf && systemctl reload ssh`, then set `sshd.password_authentication: true` in the host's `main.yml` and re-run. |
| A vault file is unreadable | It must be ansible-vault encrypted; the helpers re-encrypt a plaintext file on the next write. |
| `make dry-run` fails with `python3-apt must be installed to use check mode` | The target lacks `python3-apt`; a normal bootstrap run installs it through the `apt` module, or install it directly and re-run. |
| `NODE_PORT` reachable from the internet | The base firewall is missing or disabled: `nft list table inet basefw` / `systemctl status firewall`; re-run `make deploy TAGS=firewall`. (The NetBird agent adds one extra `iifname "wt0" counter … accept` rule of its own; that is expected.) |
| Proxy clients cannot connect after a Panel config push | The pushed Xray inbound port is not open: add it to `firewall.public_tcp_ports` in the host's `main.yml` and re-run `make deploy TAGS=firewall`. |
| SSH/overlay lost after applying the firewall | Recover from the provider console: `systemctl stop firewall` (then `nft delete table inet basefw`), fix the knobs, and re-run. |
| Panel cannot reach the node after the firewall | Check `wt0` is up (`ip -4 -o addr show wt0`), that the Panel's node address is the node's **overlay** IP, and that the tenant ACL allows `NODE_PORT` (`nft list chain ip netbird netbird-acl-input-rules` on the node shows only `9100`/`6060` by default — the overlay drops the rest). |

Useful commands:

```bash
make print [HOST=<host>]                        # resolved vars incl. vault
ssh <host> 'cd /opt/remnanode && docker compose logs -f'
ssh <host> 'cd /opt/remnanode && docker compose ps'
ssh <host> 'systemctl status crowdsec crowdsec-firewall-bouncer prometheus-node-exporter'
ssh <host> 'systemctl status firewall && nft list table inet basefw'
```

## 7. Secrets and safety

- Never commit `vault.yml` (gitignored, even when encrypted).
- The vault password file is required to decrypt any vault.
- `SECRET_KEY` authenticates the node to the Panel — treat `vault.yml` as a live
  credential store and keep `NODE_PORT` off the public internet (the Panel reaches
  the node over the overlay).
- Monitoring knobs in `host_vars/<host>/main.yml`: per-component
  `monitoring.{node_exporter,crowdsec,alloy}.enable`,
  `monitoring.node_exporter.collectors`,
  `monitoring.crowdsec.generate_webui_machine_password`, and Alloy journal
  presets (`monitoring.alloy.journal_presets` / `journal_extras`).
- `make rotate [SECRET...] HOST=<host>` is policy-driven by
  `rotate_policy.yml`. This project declares every vault key as operator-, project- or
  service-owned with `rotate: never`, so no key is eligible and rotation is refused; update a credential deliberately (for example through the
  Panel for `vault_remnanode_secret_key`) and save the vault with `make edit`.

## 8. Manual verification on a disposable host

The cases `tests/` cannot cover: they need a real node, the Panel, the overlay and
destructive steps. Run them on a disposable host with its own inventory and vault
password file, read-only checks first, destructive ones last, and evidence under
`/tmp/opencode/test-run-<stamp>/artifacts/<case>/`, redacted. The expected result
is the contract — a deviation is a defect to record, not a reason to skip.
`AGENTS.md` holds the environment boundaries, execution rules and defect
severity; `tests/` holds the automated suite.

### Bootstrap, deploy and host lifecycle

- [ ] `make prep HOST=<node> IP=<addr>` scaffolds the inventory entry,
      `host_vars/<node>/` and an encrypted `0600` vault; the
      `CHANGE_ME_HOST_IP` placeholder is refused until replaced; a second run is
      idempotent and `FORCE=1` is required to replace an existing address.
- [ ] `make hostkeys` refuses a changed host key after printing its
      fingerprint and leaves `known_hosts` intact; `FORCE=1` replaces it. One
      unreachable host does not truncate or partially write the file.
- [ ] With a stale `known_hosts` entry the bootstrap probe fails naming the host
      key (not the credentials) and points at `FORCE=1`; the same
      run after accepting the key reaches the host.
- [ ] `make deploy`: `iac` created with passwordless sudo and the
      configured keys, the admin account with password sudo, Docker Engine and
      Compose v2 present. A second run leaves the host `changed=0` (`add_host` on
      the probe play is the documented non-idempotent step).
- [ ] `make dry-run` on a bootstrapped host **before** the monitoring packages are
      installed completes: the check-mode guard skips absent units instead of
      failing on `systemctl start`.
- [ ] `make deploy` converges the overlay, monitoring, firewall, SSH hardening
      and the node; a second run reports `changed=0` on the managed host.
- [ ] The node appears in the Panel, its container is running, and the Panel
      pushes configuration over the overlay (`docker logs remnanode`).
- [ ] A host-side `SIGKILL` of the container PID restarts it (`RestartCount`
      increments, listener returns). `docker kill` is a manual stop and does not
      trigger `restart: always`; do not use it as a crash test.
- [ ] After a reboot, SSH, the overlay, the firewall, the monitoring units and
      all containers return, and the node reconnects to the Panel.

### Roles

- [ ] Agent: the key comes from the host's own `vault_netbird_setup_key`, the peer
      joins the documented groups, carries no unexpected routes, gets `wt0`, and
      the status shows the FQDN and overlay address. Without a key it fails before
      starting the container.
- [ ] Monitoring: packages and units are installed; node_exporter and CrowdSec
      listen on the overlay only (`ss -lntp`, plus an off-host probe); the bouncer
      is loaded in nftables. With `monitoring.alloy.enable`, all containers run and an
      unreachable Loki is a warning, not a failure.
- [ ] `monitoring.alloy.verify_receiver.mode: ack` (both URL knobs empty): the run
      passes, `alloy-verify-receiver` is up and listens only on
      `127.0.0.1:<port>`, and the acknowledged-sent timestamp advances; flipping
      the mode back to `disabled` removes the container on the next run.
- [ ] `verify_push: true` with a central receiver on a closed port (no local
      receiver) fails the run and names the knob.
- [ ] Monitoring component off: disabling `node_exporter` (or CrowdSec) stops and
      disables only that unit. Master off (untagged `playbooks/monitoring.yml`)
      stops and disables all units and removes the Alloy stack, keeping packages;
      re-enabling restores them without reinstalling.
- [ ] `make deploy TAGS=monitoring` with `monitoring.node_exporter.enable`,
      `monitoring.crowdsec.enable` and `monitoring.alloy.enable` all false
      retires the slice (the cleanup tasks inherit the tag); the same holds for
      `TAGS=agent` with `netbird.enable: false` on a disposable host.
- [ ] Firewall: default drop; only loopback, overlay, WireGuard, established,
      ICMP and the declared public/admin ports are accepted; `NODE_PORT` is not
      reachable from the public internet; a list without the SSH port is refused
      before applying; the rule set is identical on a re-run (the agent's own
      `wt0` rule is expected).
- [ ] SSH hardening: key-only login is proven, password and keyboard-interactive
      login are refused, the effective `sshd -T` policy matches the knobs, and a
      broken verification rolls the drop-in back. The refusal path (no keyed
      login available) is exercised on a host without an authorized key.
- [ ] Remnanode: the compose file is rendered `0600`; the container runs with
      `restart: always` and `NET_ADMIN`; the listener answers on `NODE_PORT`.
- [ ] Helpers: missing secrets are generated once, existing values are never
      rotated, the vault stays encrypted and sorted, and the rendered files are
      mode-restricted.

### End-to-end and external contract

- [ ] Preflight: a placeholder address, `ansible_user: root` and an out-of-range
      ansible-core each fail with an actionable message and the override flag.
- [ ] External probes: SSH and the declared Xray ports are reachable, `NODE_PORT`
      is not, the overlay path reaches the node, and the Panel sees the node
      healthy after a config push.
- [ ] Vault: `make view` decrypts, a no-op `make edit` keeps the keys
      alphabetical and the file encrypted, and a plaintext vault is re-encrypted
      on the next write; a save is refused when a deploy changed the vault during
      the edit.
- [ ] Upgrade and rollback: `make deploy TAGS=remnanode` with the pinned
      `remnanode_version` recreates the container; rolling back to the previous
      version tag and re-running does the same. Never use `latest`.

### Negative and destructive

- [ ] A changed host key is refused; `FORCE=1` replaces it; the file is not
      truncated when one host is unreachable.
- [ ] An empty `vault_netbird_setup_key`, an empty `vault_remnanode_secret_key`
      and a firewall list without the inventory SSH port each fail with a
      message naming the variable and the fix.
- [ ] A missing vault fails with the scaffold/recovery instruction; a plaintext
      vault is encrypted on the next write.
- [ ] A container crash (host-side SIGKILL) is recovered; a full disk and an
      interrupted write fail safely without leaving half-written state.

### Security

- [ ] `git ls-files` shows only `example/` under `inventory/host_vars`; `gitleaks`
      finds nothing in the tree or history.
- [ ] The vault is encrypted and `0600`; `iac` has NOPASSWD sudo and the admin
      account requires a password.
- [ ] The effective sshd policy closes password and keyboard-interactive login;
      root follows `sshd.permit_root_login`; the `iac` key still works.
- [ ] A `-vvv` run of the secret-bearing roles contains no vault value and no
      `NB_SETUP_KEY` (the container-info probe is `no_log`).
- [ ] Containers are not privileged, do not mount the Docker socket, and carry
      only the needed capabilities; nothing listens outside the overlay (the
      CrowdSec bouncer on loopback is expected).
- [ ] Stack directories are `0700`, secret-bearing files `0600`, and
      `<node-ip>:NODE_PORT` times out from outside. Never capture `make print`
      into a log, ticket or transcript.

### Convergence and contracts

- [ ] Monitoring converges off and back on through the untagged and the
      tag-scoped paths, per component and as a master switch.
- [ ] The full site and the firewall converge to `changed=0` on a re-run.
- [ ] The overlay peer reports its FQDN, address and a connected state; the
      Panel path still works after the convergence runs.
- [ ] `AGENTS.md`, `docs/` and this runbook match observed behaviour; a
      contradiction is recorded as a defect.

### CrowdSec engine and blocklist importer

The engine is pinned to `crowdsec_version` (currently 1.8.3) from the packagecloud
bookworm repository; Debian's own trixie package is older. An existing
installation is archived to `/var/backups/crowdsec-pre-<version>.tgz` (and its
bouncer configuration to
`/var/backups/crowdsec-firewall-bouncer-pre-<version>.tgz`) before the pinned
upgrade; a host without either state directory — a first deploy — has nothing to
archive, so no backup file is written.

The optional blocklist importer runs next to the LAPI and is controlled by:

- `monitoring.crowdsec.blocklist_import.enable` — deploy the importer;
- `monitoring.crowdsec.blocklist_import.preset` — `embedded` (~20k
  high-confidence IPs), `server` (conservative server set), or `max` (all
  feeds);
- `monitoring.crowdsec.blocklist_import.interval` — seconds between runs;
- `monitoring.crowdsec.blocklist_import.max_decisions` — total decision cap
  (`0` = no cap);
- `monitoring.crowdsec.blocklist_import.batch_size` — API batch size;
- `monitoring.crowdsec.blocklist_import.decision_duration` — decision TTL;
- `monitoring.crowdsec.blocklist_import.extra_env` — extra importer environment
  variables (for example per-feed `ENABLE_*` toggles).

Credentials are generated into the host vault as
`vault_crowdsec_blocklist_import_machine_password` and
`vault_crowdsec_blocklist_import_bouncer_key`; the machine account writes decisions and
the bouncer key reads existing decisions for deduplication.
