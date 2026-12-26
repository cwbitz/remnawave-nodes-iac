# AGENTS.md

Ansible control node that manages the **Remnawave proxy Nodes** — the
`remnawave/node` containers a Remnawave Panel pushes Xray-core proxy
configuration to — on Debian-family VPSes, from a blank first boot: host
bootstrap, NetBird overlay join, host monitoring/security, the host firewall, then
the Remnawave Node. Idempotent and version-controlled.

This project owns **only the nodes**. The Remnawave Panel and the central
observability stack live in the sibling `docker-stack-iac` project and the NetBird
management server in `netbird-management-iac`; both are consumed strictly
through their public interfaces. Boundaries and scope are in
`docs/components/panel-contract.md`.

Managed hosts live in the gitignored `inventory/hosts.yml` (committed template
`inventory/hosts.yml.example`, topology only) and are never hardcoded into docs,
roles, or templates; the project-owned baseline for every managed host (engine
range) is committed in `inventory/group_vars/all/main.yml`. Every host is in the
single `remnanodes` group — the play target
for every playbook. The shared SSH connection wiring lives in
`inventory/group_vars/all/main.yml`; every per-host knob (bootstrap, monitoring,
firewall, SSH hardening) lives in `inventory/host_vars/<hostname>/main.yml`.

`make deploy` is the one-shot entry point: it bootstraps every host in the
`remnanodes` group (one `playbooks/bootstrap.yml` run per host, stopping at the
first failure), then runs `playbooks/site.yml` (overlay join + monitoring, then
the Remnawave Node). `HOST=<name>` restricts the bootstrap to that node.

## Secrets and local-only files

- `inventory/host_vars/<hostname>/vault.yml` — **gitignored, never committed**
  (even encrypted). The single per-host vault holding the SSH identity values
  (`vault_user_root_pam_password` / `vault_user_iac_pam_password` / `vault_user_admin_pam_password`), the NetBird
  setup key (`vault_netbird_setup_key`), the Remnawave node secret
  (`vault_remnanode_secret_key`) and the control-generated service-account
  passwords (`vault_user_iac_pam_password`, and `vault_user_admin_pam_password` only
  when `users.admin.username` is true). Schema reference:
  `inventory/host_vars/example/vault.yml.example`.
- Vault password file:
  `~/.config/projects/remnawave-nodes-iac/ansible_vault_password` (set in
  `ansible.cfg`; auto-generated on the first vault-using target such as `prep`,
  `deploy`, `edit`, `view`, `dry-run`, `print`, or `lint`). An encrypted vault
  cannot be read without it.
- A vault file must never stay plaintext: `write_vault` always encrypts, and a
  plaintext `vault.yml` is re-encrypted on the next write.

## Commands

- Control-node prerequisites: ansible-core within the supported range (pinned in
  `.tool-versions`, currently 2.19.x; asserted by the `playbooks/site.yml`
  preflight), Python 3, `openssl`, and the Galaxy collections in `requirements.yml`.
- `make install` — pinned toolchain (mise/asdf), Galaxy collections, `sshpass`,
  and Keychain 3. Keychain is a fallback ssh-agent used only when a configured
  private key has permissions OpenSSH rejects (e.g. WSL `/mnt/c`); every
  SSH-consuming target runs through `scripts/run-with-ssh-agent.sh`. A
  permission-refused key is loaded via stdin only as an explicit escape hatch
  (`AGENT_ALLOW_INSECURE=1` plus a passphrase-protected key), and identities
  expire after `agent_key_lifetime` (default `8h`).
- `make prep` / `view [HOST=]` / `edit [HOST=]` — the vault
  password file and the per-host vault; `view` covers every host (or one with
  HOST), and `edit` targets HOST, or the single host when the inventory holds
  exactly one (a plaintext vault is encrypted first, the keys are re-sorted
  alphabetically on save, and a save is refused when the vault changed while the
  editor was open).
- `make prep HOST=<name> [IP=] [PORT=]` — scaffold
  `inventory/hosts.yml` (from the committed `example/` when absent) and
  `inventory/host_vars/<name>/`, encrypt the scaffolded `vault.yml`, and ensure
  `<name>` exists under `remnanodes.hosts` in `inventory/hosts.yml`
  (idempotent; HOST defaults to the single inventory host, else `remnanode-1`). `IP`/`PORT` write that
  entry's `ansible_host`/`ansible_port`; an empty `IP` leaves the
  `CHANGE_ME_HOST_IP` placeholder the site preflight rejects, and a differing
  existing entry is only overwritten with `FORCE=1`. Files are rendered
  comment-free from the committed `example/` templates by
  `scripts/render_clean_template.py` (the scaffolded `vault.yml` also drops every
  blank line, via `--strip-blank-lines`); the inventory edit is line-based and
  comment-preserving (`scripts/ensure_inventory_host.py`).
- `make deploy [HOST=]` — refresh the host keys (`make hostkeys`)
  and bootstrap one host; `make deploy` does the same for every node first (only
  `HOST` when set). When `HOST` is set the host-key refresh covers only that
  host and a scan failure is fatal; a full deploy downgrades a failed host key
  scan to a warning and updates the rest.
- `make rotate [SECRET...] HOST=<host>` — policy-driven rotation
  (`rotate_policy.yml`); all current keys are operator/project/service `rotate: never`, so no
  key is auto-rotatable and a request is refused. Exactly
  one host is required when a policy makes a key eligible.
- `make update [HOST=]` — query Docker Hub / GHCR for newer stable tags matching
  each pinned image's prefix/suffix shape, show the consequences warning
  (container recreation, dropped proxy connections, possible upstream breaking
  changes, no automatic rollback), require confirming `y` at the `N/y`
  prompt, rewrite the `# renovate:`-annotated version pins, then run
  `make deploy` for the selected nodes.
- `make agent` / `make monitoring` — the overlay join and the host
  monitoring/security parts (`make monitoring` joins the overlay first). The host
  firewall (`roles/firewall`), key-only SSH (`roles/sshd`) and the agent
  (`roles/agent`, `netbird.enable`) are part of `site.yml`; `make deploy
  TAGS=firewall` / `TAGS=sshd` runs only one of them. With
  `monitoring.alloy.verify_push` the run snapshots Alloy's write counters and
  fails when no new sample was acknowledged or a write was dropped while it
  waited; `monitoring.alloy.verify_receiver.mode: ack` (test nodes only) runs a
  loopback-only acknowledging receiver, derives both push URLs from
  `verify_receiver.port` and switches the check on.
- `make dry-run` / `make deploy` — preview / one-shot deploy. The first
  `make dry-run` needs `make deploy` first (the `iac` account and its key
  must exist); check mode skips the overlay wait, so it also works before the
  first agent deployment. `HOST=<name>` (or a comma-separated list) narrows every
  step — the per-host bootstrap loop, `site.yml`, `agent`/`monitoring`, `dry-run`
  and `print` — to those nodes; without it the deploy covers every `remnanodes`
  host.
- The internal `make lint` (`--syntax-check` + `ansible-lint` + `yamllint` +
  `shellcheck` + Python syntax + `tests/knob_contract.yml` +
  `scripts/audit_example_knobs.py` +
  `scripts/check_host_keys.py`, `scripts/check_repo_privacy.py` and a `gitleaks`
  tree scan) is run by CI and hidden from `make help`. The audit keeps
  `host_vars/example/main.yml` a complete, value-accurate mirror of every
  operator knob; the contract playbook checks the schema against the role
  domains; the host-key guard rejects any tracked SSH host-key verification
  bypass; the privacy check rejects tracked local-only trees, credential files
  and real addresses or host names (allowlist in `.privacy-allowlist`), and CI
  repeats the gitleaks scan over the full history. `make test` runs the helper unit
  suite (`tests/`, pytest).
- `make print [HOST=]` — resolved host vars incl. decrypted vault.

## Change workflow

- **Every change lands through a pull request.** Work on a `<type>/<slug>` branch
  (`fix/vault-path`, `feat/host-timezone`, `ci/pr-title-gate`), open a PR against
  `main`, wait for the required checks, and squash-merge it.
- **The PR title becomes the commit on `main`.** Squash sets it verbatim, so it
  must be a Conventional Commit: `<type>(<scope>)?: <description>` with
  `feat | fix | chore | docs | refactor | test | ci | build | perf`. The `pr-title`
  check rejects anything else, because release-please cuts the release from that
  title and an invalid one silently drops out of the changelog.
- **Squash is the only merge method.** Merge commits and rebase are disabled, so
  the PR title is exactly the commit that lands and the `pr-title` check is what
  release-please reads. Merged branches are deleted automatically.
- **Required checks** on the `Protect main` ruleset: `lint` and `pr-title`, with
  the branch up to date with `main`. There are no required approvals, so a solo
  change merges as soon as CI is green. The ruleset also forbids deleting `main`
  and force-pushing to it, and it carries **no bypass actor**: neither the owner
  nor an agent working with the owner's credentials can push to `main` directly.
- **One concern per PR.** Unrelated fixes, dependency bumps and docs for a
  different concern belong in their own PR, so each squash commit stands alone and
  can be reverted on its own.
- **Break-glass is a ruleset change, not a bypass.** When the checks themselves are
  unusable (a GitHub Actions outage, or a required check that cannot pass), the
  owner temporarily disables the `Protect main` ruleset, lands the fix, and
  re-enables it. That is an explicit, visible action; there is no standing bypass.
- **Release PRs take the same path.** release-please opens one on
  `release-please--branches--main`, and the `release-please` workflow enables
  auto-merge for a patch release and, once the project is at `1.0.0` or later, a
  minor release; a major release — and a pre-1.0 minor, where a feature and a
  breaking change both bump the minor — stays open for a manual merge.

## Important gotchas

- The deploy **requires the non-root service account**: `playbooks/site.yml`
  asserts `ansible_user == 'iac'` (override with `allow_root_login=true`).
- SSH hardening (`roles/sshd`, applied by `site.yml`) is **self-protecting**:
  it closes password login, so it refuses to run unless the `iac` account has
  a public key and a key-only login is proven — and it reverts itself when a
  verification fails. `sshd.password_authentication` and
  `sshd.kbd_interactive_authentication` keep password login open when true;
  `sshd.permit_root_login` pins the root policy.
- The overlay is off by default (`netbird.enable: false`): enable it on every
  node the Panel and the central Prometheus/Alloy must reach, since monitoring
  binds the exporter to the overlay address.
- Host keys are refreshed before every bootstrap/deploy; a **changed** key is
  refused after printing its fingerprint — verify it out of band, then re-run
  `make hostkeys FORCE=1`.
- Keep a node's `NODE_PORT` off the public internet — the Panel is the TLS client
  and reaches the node over the NetBird overlay (enable `firewall.enable` so
  `roles/firewall` enforces it; see
  `docs/components/panel-contract.md`).
- The Remnawave Node image publishes version tags (e.g. `3.4.6`) as well as
  `latest`; `remnanode_version` is pinned to a version tag and Renovate tracks it.
  Never use `latest` — a moving tag makes a rollback impossible.
- Never commit a rendered `docker-compose.yml` (gitignored): it holds the live
  `SECRET_KEY`.

## Conventions

### Operator knobs: service groups

The service knobs are grouped mappings (`firewall`, `sshd`, `monitoring`,
`netbird`) in the host's `main.yml`; the host-level, bootstrap and application
knobs stay flat. Each group cascades in `inventory/group_vars/all/knobs.yml`:

- `<group>_defaults` — the project defaults, the single source of truth.
- `<group>_cfg` — `combine(..., recursive=True)` of the defaults and the
  operator mapping, so a host overrides only the keys it changes.
- flat `<name>_*` variables derived from `<group>_cfg` — the names the roles,
  templates and playbooks consume. They are not operator knobs: never set them
  in `host_vars`, and never duplicate a default in `roles/*/defaults/`.

`inventory/knob_schema.yml` validates each group mapping plus every nested knob
(dotted paths in `operator_knob_nested`), `tests/knob_contract.yml` exercises the
accept/reject cases, and `scripts/audit_example_knobs.py` keeps the example a
complete, value-accurate mirror of `<group>_defaults`.

### Ansible: probe & bootstrap host targeting

Shared by the `*-iac` repos; keep this chain statically resolvable so
`--syntax-check` stays clean:

- **Control-node-only plays** (preflight, the SSH probe, `host_keys`,
  `ssh_agent_load`) use `hosts: localhost` + `connection: local` — never
  `hosts: all` + `connection: local`.
- **The action play that follows a probe** targets a host/group that resolves from
  the static inventory. Never target a dynamic-only group: it forces either an
  empty-group declaration in the inventory or a `--syntax-check` "Could not match
  supplied host pattern" warning.
- **Single-host bootstrap** targets the probed host **by name**, with a safe
  default —
  `hosts: "{{ bootstrap_host | default(groups['<group>'] | default([]) | first | default('', true)) }}"` —
  and `make <target> HOST=<name>` passes `-e bootstrap_host=<name>`.
- **Multi-host bootstrap** targets the real inventory group. `add_host` only
  injects the probed identity/vars onto a host already present in the inventory;
  it never creates a play target.
- **The probe must verify escalation, not just login.** An identity other than
  `root` is usable only when it can actually become root: proven with
  `sudo -n true` for the NOPASSWD `iac` account, while the password-sudo
  `admin` identity is proven with `sudo -S` and its password; the `root`
  identity needs no escalation. The probe order is `iac -> root -> admin`; a
  half-provisioned account (login OK, sudoers not yet written) must never be
  chosen, or the bootstrap can no longer repair that host.

### Image version baseline

Every tag is a role constant in `roles/*/vars/`, each with a
`# renovate: datasource=docker depName=<image>` annotation (see `renovate.json`).

| Component | Registry | Version var |
|---|---|---|
| remnawave/node | dockerhub | `remnanode_version` (pinned version tag) |
| netbird-agent | ghcr.io | `netbird_agent_version` |
| alloy | dockerhub | `alloy_version` |
| nginx (verification receiver) | dockerhub | `alloy_verify_receiver_version` |
| CrowdSec | packagecloud Debian repo (pinned) | `crowdsec_version` |
| CrowdSec bouncer | Debian package (pinned) | `crowdsec_firewall_bouncer_version` |
| CrowdSec blocklist importer | ghcr.io | `crowdsec_blocklist_import_version` |

## Testing and verification

Two layers, and only one of them is executable:

- **Automated** — `make lint` (playbook syntax check, `ansible-lint`, `yamllint`,
  `shellcheck`, Python syntax, the knob-schema/example audit, the host-key and
  repository-privacy checks, `gitleaks`) and `make test` (the helper suite under
  `tests/`). Both run in CI on every change.
- **Manual** — the cases that need a real node, the Panel, the overlay and
  destructive steps. They are a checklist in `docs/RUNBOOK.md` and are re-run when
  a role, the bootstrap, the firewall/SSH path or the vault lifecycle changes.
  `tests/` covers the helpers, not a live SSH session or a running stack.

Scope: every playbook (`site`, `agent`, `monitoring`, `bootstrap`, `host_keys`,
`ssh_agent_load`, `validate_knobs`), every role (`agent`, `monitoring`,
`firewall`, `users`, `sshd`, `remnanode`, `helpers`), the control-node helpers,
the Makefile interface and the per-host vault lifecycle.

### Environment and safety boundaries

- **Live hosts are read-only by default.** Inspect them with `make print`,
  `make print HOST=<name>`, `docker inspect`, `systemctl status` and external
  probes. A state-changing run needs explicit operator authorization, a recovery
  path, and an acknowledgement that the service may be interrupted; treat the
  authorized host as disposable for the run and back up before destructive steps.
- **Prefer a disposable host** (systemd, Docker Engine with Compose v2, nftables,
  sshd, Debian-family) whose data can be thrown away; multi-host behaviour needs
  at least two of them.
- **External dependencies**: the NetBird overlay and the Remnawave Panel are
  separate systems. Joining the real mesh or letting the Panel see a test node is
  a state change in those systems and needs explicit consent.
- **Isolate the test environment**: its own inventory (never the real
  `inventory/hosts.yml`) and its own vault password file.
- **Ask before creating resources** — hosts, DNS records, storage paths — and
  before anything that costs money or touches a system outside the test host.
- **Order of work**: read-only checks first, then state-changing cases, then
  destructive ones; snapshot or back up before every destructive step.
- **Never print, paste or commit secrets.** Redact evidence before quoting it; a
  secret in a log or a report is itself a defect to record.

### Execution rules

- Write the expected result before running a case; never backfill it. A plan
  written from the results is not a plan.
- Cases are independently runnable; declare prerequisites where order matters.
- A defect gets a reproducing case before anything else happens.
- Separate product defects from environment failures, and state the evidence for
  that call.
- Skip only with a recorded reason; never count an unexecuted case as a pass.
- No change to the product to make a case pass; no drive-by fixes.
- Re-run the affected cases after a fix, on the same level, before closing it.

### Recording and defects

- Keep raw logs, `-vvv` output, `docker inspect`, `systemctl status` and probe
  responses under `/tmp/opencode/test-run-<UTC stamp>/artifacts/<case>/`; never
  store a decrypted vault, and redact before quoting.
- Severity: `blocker` (data loss, outage, security), `major` (feature unusable, or
  docs contradict behaviour), `minor`, `nit`. Each entry carries a minimal
  reproduction, expected vs actual, impact, evidence path and a suggested fix;
  merge entries that share a root cause.
- A one-off run log does not live in the repo. A conclusion that changes the
  contract is folded into this file or `docs/RUNBOOK.md`; the automated cases stay
  in `tests/`.

### Definition of done

- `make lint` and `make test` green;
- the manual checklist passes on the disposable host, and a second run at the
  same desired state reports `changed=0` outside the documented non-idempotent
  steps;
- every destructive path fails safely with an actionable message;
- no unexplained high-severity security finding;
- every conclusion points at evidence, and every unexecuted check names the
  reason and what would unblock it.

## Detailed documentation

| Document | Covers |
|---|---|
| [`host-bootstrap.md`](docs/components/host-bootstrap.md) | Probe accounts, the `iac` automation account, Docker, mirrors, SSH wiring |
| [`netbird-overlay.md`](docs/components/netbird-overlay.md) | Joining the NetBird mesh (the `agent` role) |
| [`monitoring-security.md`](docs/components/monitoring-security.md) | node_exporter, CrowdSec, the firewall bouncer, optional Alloy |
| [`firewall.md`](docs/components/firewall.md) | The default-deny inbound base firewall (nftables) |
| [`sshd-hardening.md`](docs/components/sshd-hardening.md) | Key-only SSH (password login closed, configurable root policy, rollback) |
| [`remnanode.md`](docs/components/remnanode.md) | The Remnawave Node container |
| [`panel-contract.md`](docs/components/panel-contract.md) | Panel/NetBird interfaces, project boundaries and scope |
| [`docs/RUNBOOK.md`](docs/RUNBOOK.md) | Operational procedures (deploy, verify, rollback) |

## Rebuilt hosts

A reinstalled host changes its SSH host key, and the cached facts belong to the
old machine. Run the first deploy with `FORCE=1`: `deploy` and `dry-run` then
accept the changed key (printing the fingerprint), drop `.cache/facts` and print
the reminder to delete host-returned secrets (tokens, setup keys) from
`vault.yml`. The vault is never touched, and `FORCE=1` is the single,
fingerprint-verified override. The convention is documented in
`ansible-scaffold/docs/rebuild.md`.
