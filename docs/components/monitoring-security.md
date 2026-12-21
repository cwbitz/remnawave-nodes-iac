# Host monitoring & security

`roles/monitoring/` — optional, opt-in per host through its component toggles
(`monitoring.node_exporter.enabled`, `monitoring.crowdsec.enabled`,
`monitoring.alloy.enabled`; all default `false`). The slice runs while at least
one component is enabled and is retired when all three are off. Reached via
`make monitoring` or as part of `site.yml`. Debian-family only.

## What it installs

- `prometheus-node-exporter` — host metrics. Binds the **overlay address only**
  (`<overlay-ip>:9100`), so the central Prometheus scrapes it with no public and
  no local listener. A systemd drop-in waits for the overlay before starting it,
  so the bind survives a reboot.
- `crowdsec` — log-based detection (SSH brute force, scans) from the systemd
  journal (no rsyslog needed); its metrics listen on `:6060` on the overlay and
  its LAPI listens on the overlay address (`:8080`) so local clients and the
  central CrowdSec web UI reach it over the mesh (never on a public interface).
- `crowdsec-firewall-bouncer` — enforces CrowdSec decisions via nftables. **Not a
  base firewall**: it only acts on CrowdSec decisions (the base firewall is
  `roles/firewall`, see [`firewall.md`](firewall.md)).
- `grafana/alloy` (optional, `monitoring.alloy.enabled`) — ships host journal
  logs to a central Loki reachable at `monitoring.alloy.loki_push_url` over the
  overlay (an overlay IP, or preferably the central peer's NetBird name
  `<peer>.netbird.selfhosted`, which the alloy container resolves through the
  agent and which survives a re-enrolled central peer). With
  `monitoring.alloy.prometheus_remote_write_url` set it also scrapes
  `:9100`/`:6060` locally every `monitoring.alloy.scrape_interval` (15s) and
  remote-writes the samples to the central Prometheus, tagged `source="agent"`.
  Its own metrics/HTTP endpoint listens on the overlay address (`:12345`).
  Both write knobs are **bases**: the role appends `/loki/api/v1/push` and
  `/api/v1/write`, so a value that already carries one of those paths is
  rejected by the knob gate.

With `monitoring.alloy.verify_push: true` the role reads Alloy's own counters on
`http://<overlay-ip>:12345/metrics` after the stack is up: it snapshots them,
waits up to ~90s for
`prometheus_remote_storage_queue_highest_sent_timestamp_seconds` to advance, and
fails when no new sample was acknowledged or a write counter dropped anything
while it waited. Leave it off where the receiver may be unreachable at deploy
time.

On a test node with no central stack, `monitoring.alloy.verify_receiver.mode:
ack` deploys a `verify-receiver` container next to Alloy (same compose project,
loopback-only `127.0.0.1:<port>`, pinned nginx) that acknowledges
`/api/v1/write` and `/loki/api/v1/push` with 2xx, derives both push URLs from
`verify_receiver.port` (both URL knobs stay empty), and switches `verify_push`
on. It proves Alloy's configuration, scrape and write path and that nothing was
dropped; it does not prove that a real Loki/Prometheus ingests the data, so keep
it to test nodes. `disabled` is the default.

The Debian packages self-configure: crowdsec enables `crowdsecurity/linux` +
`crowdsecurity/sshd` and reads `ssh.service` from journald; the firewall bouncer
registers its LAPI key against the local LAPI on install. Convergence reconciles
the registration to a single canonical `cs-firewall-bouncer` entry on the
overlay address: stale registrations (the package's loopback entry, a
timestamp-suffixed duplicate, or an auto-created `<name>@<ip>` child) are pruned
by deleting their parent registration, the canonical bouncer is re-registered
with the configured API key when missing or pruned, then the bouncer service is
restarted.

## Overlay + discovery

The exporters are reachable over the overlay: `site.yml` and `monitoring.yml`
run `roles/agent` before this role, and `netbird.enabled` (default `false`)
keeps every node joined.
The sibling `docker-stack-iac` Prometheus receives the metrics through the Alloy
remote-write push; nothing scrapes the node from outside, and the push cadence
(`monitoring.alloy.scrape_interval`) has to stay inside the dashboards' 60s
`rate()` window.

## Disabling

`playbooks/site.yml` includes the role while at least one component is enabled
and runs its `cleanup` tasks when all three are off;
`roles/monitoring/tasks/main.yml` runs the same cleanup for a component disabled
on its own. Cleanup stops and disables
`prometheus-node-exporter` (`monitoring.node_exporter.enabled: false`), stops
and disables `crowdsec` and `crowdsec-firewall-bouncer`
(`monitoring.crowdsec.enabled: false`), and takes the Alloy compose stack down
(`monitoring.alloy.enabled: false`, only when a rendered
`/opt/monitoring/docker-compose.yml` exists). Packages and rendered configuration
stay in place, so re-enabling a component needs only `make deploy`; units are
guarded on `ansible_facts.services`, so a host that never installed them is
untouched.

The role gathers facts itself, so it does not depend on a prior fact-gathering
pass. A host with every component disabled is cleaned up without installing
anything; the overlay is controlled separately by `netbird.enabled`.
