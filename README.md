<div align="center">

# Remnawave Nodes IaC

Ansible IaC that manages the **Remnawave proxy Nodes** — the lightweight
`remnawave/node` (Xray-core) containers that a Remnawave Panel pushes proxy
configuration to. It manages each node from the very first boot of a blank
Debian-family VPS: host bootstrap, NetBird overlay join, host monitoring and
security, then the Remnawave Node itself.

From a blank VPS to a ready Remnawave node

[![License](https://img.shields.io/badge/license-MIT-blue.svg?style=flat-square)](LICENSE)
</div>


The **Panel** (control plane) and the central observability stack live in the
sibling `docker-stack-iac` project; the **NetBird management server** lives in
`netbird-management-iac`. This project owns only the nodes and consumes those
control planes through their public interfaces (`NODE_PORT` / `SECRET_KEY` for the
Panel, the management URL + a setup key for the overlay).

## What it manages

```
┌──────────────────────────── Remnawave node VPS ────────────────────────────┐
│                                                                            │
│  remnanode (Xray-core)          netbird agent          host security       │
│   network_mode: host   ───────  joins the overlay  ─── node_exporter       │
│   listens on NODE_PORT          (wt0)                  CrowdSec + bouncer  │
│   firewall: default-deny inbound (declared ports / wt0 / WireGuard only)   │
│        ▲                                                                   │
└────────┼───────────────────────────────────────────────────────────────────┘
         │ Panel -> Node internal API (NODE_PORT, SECRET_KEY)
         │ NetBird overlay -> Alloy scrapes :9100 and :6060 locally,
         │                    then remote-writes to central Prometheus
```

1. **Host bootstrap** (`playbooks/bootstrap.yml`, `make deploy`): probes
   the SSH identities `iac → root → admin`, creates the
   least-privilege `iac` automation account (NOPASSWD sudo) when needed, and installs Docker
   Engine + the Compose v2 plugin. Optionally sets APT/Docker registry mirrors
   and the kernel IPv6 switches (`ipv6_enable`) that the Panel's dual-stack
   `listen: "::"` profile depends on.
2. **Overlay** (`roles/agent`, `netbird.enable`): joins the host to the NetBird
   mesh so the Panel and the central Prometheus/Alloy reach it with no public
   port.
3. **Host monitoring + security** (`roles/monitoring`): each component is
   independent — `prometheus-node-exporter` when
   `monitoring.node_exporter.enable`, `crowdsec` + its nftables
   `crowdsec-firewall-bouncer` when `monitoring.crowdsec.enable`, and the Alloy
   container stack when `monitoring.alloy.enable`. The slice runs while any one
   is enabled and cleans up when all three are off.
4. **Host firewall** (`roles/firewall`, opt-in via `firewall.enable`): a
   default-deny inbound base firewall (a dedicated nftables table), so
   `NODE_PORT` — and everything else — is reachable only over the overlay. The
   overlay, the WireGuard UDP port and the declared public ports (the SSH/admin
   port included) stay open.
5. **SSH hardening** (`roles/sshd`): a drop-in that closes password login
   by default and applies `sshd.permit_root_login` (key-only administration via
   the `iac` key); the password/root policy follows the `sshd` knobs and the
   role verifies the effective configuration and rolls back when the key login
   cannot be proven.
6. **Remnawave Node** (`roles/remnanode`): renders `/opt/remnanode/docker-compose.yml`
   and runs the `remnawave/node` container with `NODE_PORT` / `SECRET_KEY`.

## Remnawave Node inputs

In the Panel go to **Nodes → Management**, add the node, and click
**Copy docker-compose.yml**. It looks like this:

```yaml
services:
  remnanode:
    container_name: remnanode
    hostname: remnanode
    image: remnawave/node:3.4.6
    network_mode: host
    restart: always
    cap_add:
      - NET_ADMIN
    ulimits:
      nofile:
        soft: 1048576
        hard: 1048576
    environment:
      - NODE_PORT=2222
      - SECRET_KEY="xxxxxx"
```

Only the two environment values are needed: `NODE_PORT` is a plain per-host
setting and `SECRET_KEY` is the only node-specific secret. The Panel's sample may
show `latest`; the role renders the pinned `remnanode_version`
(`roles/remnanode/vars/main.yml`).

```yaml
# inventory/host_vars/<host>/main.yml
remnanode_node_port: "2222"

# inventory/host_vars/<host>/vault.yml
vault_remnanode_secret_key: "xxxxxx"
```

The rest of that compose file is the committed template
`roles/remnanode/templates/remnanode/docker-compose.yml.j2` — rendering is the
source of truth; never edit the file on the host.

> Keep the node's `NODE_PORT` **off the public internet**: the Panel is the TLS
> client and reaches the node over the NetBird overlay. Enable
> `firewall.enable` (opt-in, default `false`) so `roles/firewall` drops
> `NODE_PORT`; see `docs/components/panel-contract.md`.

## NetBird overlay inputs

The management server is owned by the sibling `netbird-management-iac` project;
this project holds both inputs itself — the non-secret management URL in the
host's `main.yml` and the enrollment setup key in the vault:

```yaml
# inventory/host_vars/<host>/main.yml
netbird:
  enable: true
  management_url: ""   # empty = NetBird Cloud; a self-hosted mesh sets its URL

# inventory/host_vars/<host>/vault.yml
vault_netbird_setup_key: "..."   # this node's enrollment key
```

The setup key's auto-group decides which peers the central observability stack
discovers (`endpoint` by default: route-less, no exit/LAN routes).

## Requirements

- A fresh **Debian 13** VPS reachable over SSH as `root` (only `root` is required
  initially; the bootstrap creates the `iac` automation account). No Docker and
  no prior system update are needed.
- On the control node: `mise` or `asdf`, `openssl`, and SSH access to the host.
  `sshpass` is only needed for the `make deploy` password probe and is
  auto-installed by `make install`; `make install` also installs the pinned
  Keychain 3 (an ssh-agent fallback used only when a private key's permissions are
  rejected by OpenSSH, e.g. under WSL).

## Quick Start

Run `make help` for the public target list. A minimal first deployment:

```bash
# 1. Toolchain + collections
make install

# 2. Scaffold a host from the committed template (vault.yml is encrypted for you,
#    the host is added to inventory/hosts.yml, and the generated files are
#    comment-free; vault.yml also has its blank lines stripped). HOST defaults to
#    the single inventory host, else remnanode-1; IP writes ansible_host
#    (otherwise the entry keeps the CHANGE_ME_HOST_IP placeholder the site
#    preflight rejects), PORT sets ansible_port.
make prep HOST=remnanode-1 IP=203.0.113.10

# 3. Fill inventory/host_vars/remnanode-1/main.yml (non-secret: NODE_PORT,
#    NetBird URL, SSH key paths, ...), then edit the encrypted vault
#    (passwords, NetBird setup key, SECRET_KEY):
make edit HOST=remnanode-1

# 4. Deploy (bootstraps iac on the first run, then applies the node stack)
make deploy
# Optional: preview convergence once the host is bootstrapped
make dry-run
```

`make deploy` is the one-shot entry point: it bootstraps **every** host in the
`remnanodes` group (one `playbooks/bootstrap.yml` run per host, stopping at the
first failure), then deploys the node stack (`playbooks/site.yml`). On a fresh
host the `iac` automation account does not exist yet, so the per-host bootstrap
runs first and creates it. `HOST=<name>` (or a comma-separated list) restricts
every step — the bootstrap loop, `site.yml`, `agent`/`monitoring`, `dry-run` and
`print` — to those nodes; without it the deploy covers every `remnanodes` host.

## Makefile Targets

Run `make help` for the public target list (below). Internal and stage targets
are hidden from `make help` and documented in [`AGENTS.md`](AGENTS.md) /
[`docs/RUNBOOK.md`](docs/RUNBOOK.md).

| Target | Playbook | What it does |
|---|---|---|
| `make install` | — | Install the pinned toolchain, Ansible collections and control-node dependencies |
| `make prep [HOST=<node>]` | — | Scaffold a node: inventory entry + `host_vars/<host>/` (including the encrypted vault) |
| `make edit [HOST=]` / `make view [HOST=]` | — | Edit one node's vault (keys sorted on save) / print every node's vault, or one with `HOST` |
| `make rotate [SECRET...] HOST=` | `deploy` | Policy-driven rotation (`rotate_policy.yml`); all current keys are operator/project/service `rotate: never`, so it refuses until a key is explicitly made eligible. Requires exactly one host. |
| `make set <VAULT>... HOST=<host>` | `deploy` | Replace eligible vault secrets from hidden input, back up and atomically write the vault, then deploy; keys declared `set: manual` (including persistent state) are refused. Requires exactly one host. |
| `make deploy [HOST=] [TAGS=]` | `bootstrap.yml` + `site.yml` | Bootstrap every selected node (SSH identity probe, `iac` account, Docker), then the full node stack: agent/monitoring + Remnawave Node. `HOST=<name>` targets a subset. |
| `make update [HOST=]` | `site.yml` (after prompting) | Show the risk warning, require confirming `y` at the `N/y` prompt, rewrite the pinned image versions, then deploy to the selected nodes. |
| `make dry-run [HOST=]` | `site.yml --check --diff` | Safe preview. |
| `make print [HOST=]` | — | Resolved host vars incl. decrypted vault. |
| `make help` | — | Show the public target list. |

`make deploy TAGS=remnanode` (or `TAGS=monitoring`, `TAGS=firewall`, `TAGS=sshd`,
`TAGS=agent`, `TAGS=users`) runs only that role. The internal `make lint` (syntax
check + `ansible-lint`, yamllint, shellcheck, Python compile, knob contract,
example/design audits, host-key/privacy checks, gitleaks) and `make test` (the
helper unit suite) are hidden from `make help` and run in CI.

## Secrets

Never commit vaults. The single per-host encrypted vault
`inventory/host_vars/<host>/vault.yml` holds the service-account PAM passwords
(`vault_user_{root,iac,admin}_pam_password`), the NetBird setup key, the
Remnawave `SECRET_KEY`, and the control-generated service-account passwords.
SSH account names and key paths live in `main.yml`. It is gitignored and never committed, even
encrypted; the committed schema reference is
`inventory/host_vars/example/vault.yml.example`.

## Documentation

- [`AGENTS.md`](AGENTS.md) — conventions, gotchas, and the command reference.
- [`docs/RUNBOOK.md`](docs/RUNBOOK.md) — operations (deploy, verify, rollback).
- [`docs/components/`](docs/components/) — component design notes:
  [`host-bootstrap.md`](docs/components/host-bootstrap.md),
  [`netbird-overlay.md`](docs/components/netbird-overlay.md),
  [`monitoring-security.md`](docs/components/monitoring-security.md),
  [`firewall.md`](docs/components/firewall.md),
  [`sshd-hardening.md`](docs/components/sshd-hardening.md),
  [`remnanode.md`](docs/components/remnanode.md),
  [`panel-contract.md`](docs/components/panel-contract.md).

## Layout

```
inventory/                # hosts.yml(.example), group_vars/{all}, host_vars/example
playbooks/bootstrap.yml   # host init: service account + Docker (+ mirrors)
playbooks/agent.yml       # join the NetBird overlay (agent role)
playbooks/monitoring.yml  # host monitoring + security
playbooks/site.yml        # full node stack (monitoring/agent + remnanode)
roles/agent               # NetBird overlay agent (mesh join)
roles/monitoring          # node_exporter + CrowdSec + firewall bouncer (+ agent)
roles/firewall            # default-deny inbound base firewall (nftables)
roles/sshd                # SSH administration (managed sshd drop-in)
roles/users               # root/iac/admin account contract (keys, sudoers, passwords)
roles/remnanode           # the Remnawave Node container
roles/helpers/            # shared vault-secret provisioning + Docker install
docs/                     # this repo's docs (RUNBOOK.md, components/)
```

## License

See `LICENSE`.
