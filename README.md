# Homelab — master TODO

Updated: 2026-12-09 | Scope: permanent home infrastructure, management, monitoring, security and shared services. Standalone offensive/CTF/AD practice labs are excluded.

Status: `[x]` confirmed completed; `[ ]` remaining; **Verify** = previously reported, not rechecked; **Deferred** = intentionally not part of current work. Check off only after a live test or other evidence. This is the proposed master checklist for the root of `~/Code/pfSense-openwrt-homelab/`; no local repository or router files were changed by creating it.

## 0. Architecture and inventory

```text
Internet
  |
Motorola MB8600 (192.168.100.1)
  |
pfSense SG-1100 (10.10.20.1) — routing, firewall, DHCP, DNS
  |
MT6000 (10.10.20.2) — OpenWrt bridged AP, NetPulse server + agent
  |-- MT3000 — wireless upstairs extender (management IP to verify)
  |-- Clients / Bazzite virtualization host / infrastructure services
```

<p>
  <img src="assets/first-homelab-topology.svg" width="30%" alt="NetPulse Live Topology" />
</p>

| Component | Address / role | State |
|---|---|---|
| MB8600 | 192.168.100.1 | Online; custom collector verified |
| SG-1100 | 10.10.20.1 | Online; network authority |
| MT6000 | 10.10.20.2 | Online; monitoring host and AP |
| MT3000 | 10.10.20.3 intended | Extender; verify current IP/config |
| Proxmox | 10.10.20.4 previously planned/reported | Verify live status |
| Rocky syslog | 10.10.20.5 previously reported | Verify live status |
| Security Onion | 10.10.20.6 previously planned/reported | Deployment incomplete/unverified |
| NetPulse | HTTPS TCP 3100 on MT6000 | Running |
| ntopng | HTTPS TCP 3000 on pfSense | Running as last reported; verify impact |

- [x] Establish Homelab as the umbrella infrastructure project.
- [x] Keep pfSense inline and authoritative for routing, DHCP, DNS and firewall policy.
- [ ] Verify the current device/IP inventory; reserve management addresses and create internal DNS records as needed.
- [ ] Document physical/logical diagrams, hardware, software versions, service owners and dependencies.
- [ ] Keep management services IPv4-first; verify IPv6 settings before changing anything.

## 1. Cable modem — MB8600

- [x] Provision DOCSIS modem and change management password.
- [x] Confirm ICMP and HTTPS reachability from MT6000.
- [x] Test SNMP; no response using tested communities/versions. Do not assume ISP management SNMP is available.
- [x] Identify HNAP JSON API, required Referer, challenge-response flow and signed requests.
- [x] Verify modem certificate fingerprint against browser; pin certificate before sending credentials.
- [x] Build and deploy standard-library Python collector (`openwrt/scripts/motorola/motorola-modem.py`; deployed as `/usr/local/bin/motorola.py`).
- [x] Validate authenticated read-only login and live JSON retrieval (34 downstream and 4 upstream channels locked at test time).
- [x] Collect firmware, connection state, uptime, startup/BPI+ status, channel frequencies, signal levels, error counters and link aggregation status.
- [x] Add OFDM parsing in collector v0.2.0; live validation of revised OFDM field mapping remains pending.
- [ ] Verify parsed OFDM metrics against the modem GUI and distinguish SC-QAM and OFDM error counters.
- [ ] Track corrected/uncorrectable counter deltas, resets and signal trends; retain a baseline instead of relying on cumulative counts alone.
- [ ] Document login, session lifetime, safe polling, failure backoff and certificate rotation procedure; confirm logout/session cleanup behavior.

## 2. pfSense — SG-1100

- [x] Install pfSense Plus; currently reported 26.07.2-RELEASE.
- [x] Configure LAN 10.10.20.1/24, Kea DHCP and Unbound DNS with Quad9/DNSSEC.
- [x] Configure internal CA and trusted management HTTPS for `pfsense.home.arpa`.
- [x] Configure key-only SSH on TCP 2234; WAN management access disabled as previously reported.
- [x] Enable WAN private/bogon blocking.
- [x] Bind SNMPv2c to LAN IPv4 (UDP 161) and restrict polling to 10.10.20.2; allow rule above explicit deny.
- [x] Confirm bidirectional SNMP requests/responses in packet capture and pfSense visibility in NetPulse.
- [x] Test Snort; remove after memory exhaustion. Avoid repeating heavy inline deployments on 1 GB hardware.
- [x] Configure ntopng HTTPS using the internal certificate (last reported running).
- [ ] Verify actual WAN exposure, management access restrictions, DNS enforcement, Quad9 forwarding transport and current IPv6 settings.
- [ ] Review and document firewall rules/aliases, including temporary Wavlink destination block; do not remove without evaluating its purpose.
- [ ] Verify ntopng retention, CPU/RAM use and packet drops; retain only if the SG-1100 can support it without affecting routing.
- [ ] Review SNMPv2c plaintext community risk and restrict management access; evaluate SNMPv3 only if supported and useful.
- [ ] Export sanitized configuration, securely retain an unredacted recovery backup separately, and document restore procedure.
- [ ] Evaluate future firewall hardware/OPNsense only as a separate planned migration; preserve the working pfSense topology until tested.

## 3. OpenWrt and wireless

### MT6000 — primary AP
- [x] Replace vendor firmware with upstream OpenWrt 25.12.6; configure static management address 10.10.20.2.
- [x] Bridge wired ports and both radios; disable competing DHCP/routing/NAT functions; pfSense remains authoritative.
- [x] Configure both radios for Mercury SSID, WPA2/WPA3 mixed, 2.4 GHz ch11/20 MHz and 5 GHz ch48/80 MHz (last confirmed).
- [x] Configure LAN key-only SSH on TCP 2234; remove unused DHCP/PPP components.
- [x] Verify ample resources at idle and working native package installations.
- [ ] Verify LuCI management HTTPS, IPv6 and firewall/management binding after upstream firmware transition.
- [ ] Rotate any credentials previously exposed in logs/screenshots, including the Wi-Fi passphrase if still unchanged.
- [ ] Back up UCI configuration, package manifest, custom scripts and firmware recovery instructions; exclude credentials from Git.
- [ ] Record package architecture compatibility change and NetPulse upgrade/recovery process.

### MT3000 — upstairs extender (deferred until current monitoring is stable)
- [x] Configure wireless extender/backhaul; previously verified connectivity.
- [ ] Verify current firmware, management IP (10.10.20.3 intended), DHCP/NAT state and LAN-only management.
- [ ] Decide whether to retain current firmware or migrate after compatibility and recovery checks.
- [ ] Validate signal strength, roaming, wireless backhaul throughput and channel configuration.
- [ ] Add to NetPulse and central logging; back up configuration.

## 4. NetPulse — current priority

- [x] Install native ARM64 server and local agent on MT6000; no Docker required.
- [x] Resolve SQLite WAL I/O errors with rollback journaling and memory temporary storage; verify database integrity and metric growth.
- [x] Configure persistent database directory and verify agent TLS certificate pinning; agent reports wireless and system metrics.
- [x] Add SG-1100 as SNMP-polled managed device/gateway; confirm data appears in Fleet.
- [x] Configure MB8600 as External; register dedicated agent (HTTP 201) using temporary admin token.
- [x] Confirm signed ingestion transport accepts test payload (HTTP 202).
- [x] Add signed NetPulse telemetry push to Motorola collector v0.2.0; user reported device waking up in Fleet.
- [ ] **Next:** verify live collector ingestion status and Motorola's online state, model, firmware and uptime in Fleet; no fake CPU/RAM/temp values.
- [ ] Verify registration token stored in root-only `/etc/motorola/agent.json`; revoke temporary admin API token and rotate exposed adoption token if not done. Confirm existing MT6000 agent remains healthy.
- [ ] Verify revised OFDM parsing and collector behavior across multiple samples.
- [ ] Store modem credentials in a root-only file outside Git; implement/verify noninteractive mode and session reuse/backoff before unattended use.
- [ ] Create OpenWrt `procd` service for the Motorola collector, initially 60-second polling; verify startup, restart, shutdown and reboot persistence. Avoid repeated failed logins or overlapping browser sessions.
- [ ] Decide where raw DOCSIS JSON and historical counters should live; use bounded retention. Existing NetPulse fields do not natively expose all DOCSIS channel metrics.
- [ ] Evaluate a real DOCSIS-specific NetPulse integration/upstream contribution; do not overload unrelated metric fields.
- [ ] Replace NetPulse self-signed server TLS with trusted certificate; coordinate cert rotation with every pinned client to avoid breaking ingestion.
- [ ] Configure database retention, backups (consistent SQLite snapshot), restore test, and disk/memory monitoring.
- [ ] Add MT3000 once its management/network config is verified.
- [ ] Validate device liveness/offline detection, alert thresholds and any health-score assumptions.

## 5. Virtualization and infrastructure hosts

- [x] Establish Bazzite host with KVM/nested virtualization, 32 GiB RAM and dedicated VM/storage disks (last reported).
- [x] Create Proxmox VM and import/test VM storage previously; exact live deployment requires verification.
- [ ] Verify virtualization host/Proxmox live state and IPs; decide stable VM placement and resource budget.
- [ ] Resolve persistent network connectivity (Wi-Fi bridge limitations, wired bridge/routing alternatives); ensure service VMs have distinct addresses where practical.
- [ ] Verify storage mounts and backup destinations: 250 GB VM disk, 4 TB storage disk; document permissions and recovery.
- [ ] Complete infrastructure VM templates, updates, SSH keys, time synchronization and snapshots/backups.
- [ ] Avoid running every heavyweight security platform simultaneously on 32 GiB RAM; evaluate dedicated bare-metal host later if needed.
- [ ] Decide whether Docker is needed on the infrastructure host for selected services; not required for current native NetPulse work.

## 6. Central security visibility and logging

- [ ] Verify previously reported Rocky syslog receiver and its management IP; configure protected log storage, rotation and retention.
- [ ] Forward pfSense and OpenWrt logs to the central receiver; verify timestamps, parsing and delivery; extend to other infrastructure where supported.
- [ ] Complete Security Onion deployment; verify management and separate monitoring interfaces, resource sizing and packet ingestion.
- [ ] Design passive packet visibility (managed switch mirror/TAP or suitable capture forwarding); test throughput and packet drops before relying on it. Keep capture/storage burden off SG-1100 where possible.
- [ ] Evaluate Suricata/Zeek off-box and tune relevant rules; validate real detections without compromising production network availability.
- [ ] Verify Nessus infrastructure scanner VM, updates and readiness; limit routine scanning to authorized home infrastructure and record remediation.
- [ ] Decide whether Security Onion or a separate Wazuh/ELK stack serves the central monitoring role; do not deploy duplicate stacks without purpose. Prior Wazuh instance was not reliable.
- [ ] Review segmented management/IoT/guest networks and inter-VLAN policy after baseline visibility; test isolation, DNS/DHCP and rollback before migration.

## 7. DNS and remote access

- [x] Maintain pfSense Unbound + Quad9/DNSSEC as working DNS baseline.
- [ ] Verify actual DNS forwarding mode, filtering and enforcement; keep one authoritative DHCP service.
- [ ] Evaluate/deploy Technitium on a separate service IP, decide its upstream/recursive role and integrate without competing DHCP or DNS loops; retain rollback to Unbound.
- [ ] Establish internal service records, DNS statistics and appropriate blocking policies; review bypass paths (DoH/DoT) where practical.
- [ ] Deploy WireGuard with narrow access rules and split/full tunnel decision; verify remote management and DNS behavior.
- [ ] Build iPhone DNS profile/secure remote DNS design for both Wi-Fi and cellular, without exposing an unauthenticated public resolver or requiring a paid VPC.
- [ ] Verify local and remote DNS behavior, failover/recovery and access controls.

## 8. Storage, backup and PXE

- [ ] Establish NAS/shared storage (Samba) with dedicated service address, permissions and authenticated access.
- [ ] Define storage layout for VM backups, monitoring data and configuration backups; set quotas/retention where appropriate.
- [ ] Implement encrypted backup of secrets and unredacted configs outside the public repo; verify restore and off-device backup.
- [ ] Implement PXE/network boot after storage and DHCP ownership are settled; avoid introducing a second conflicting DHCP server.
- [ ] Document disaster recovery: modem, firewall, AP, monitoring database, service VMs and credential recovery.

## 9. Dashboards and unified management (deferred)

- [x] Establish NetPulse Fleet as live network-device monitoring surface; ntopng complements traffic visibility.
- [ ] Evaluate Heimdall (preferred visual style) vs Homarr as unified service launchpad; do not confuse launchpad with firewall/control plane.
- [ ] Evaluate Prometheus + Grafana for DOCSIS and other time-series metrics; build only after NetPulse and collector are stable.
- [ ] Evaluate Loki only if central log requirements justify it; avoid duplicating Security Onion/syslog ingestion unnecessarily.
- [ ] Evaluate Uptime Kuma for service availability and notifications if NetPulse does not cover the need.
- [ ] Host dashboards on the appropriate infrastructure host; keep pfSense authoritative for network control rather than loading it with every dashboard.
- [ ] Set trusted internal HTTPS and documented access links; do not revive abandoned `dashboard.home.arpa` by default.

## 10. Documentation, lifecycle and operations

- [ ] Keep this checklist at repository root (`HOMELAB-TODO.md`) and update it after verified milestones.
- [ ] Maintain per-component READMEs, config examples, sanitized diagrams, setup logs and rollback instructions.
- [ ] Add `.gitignore` for secrets, tokens, session data, private keys, real config backups and sensitive raw logs; review existing Git history before publication.
- [ ] Externalize device-specific settings and credentials from public collector code; add tests/fixtures with sanitized samples, license and usage notes.
- [ ] Track versions, firmware provenance, security updates and maintenance windows; continue existing security advisory reviews.
- [ ] Document recurring health checks, disk usage, data retention, resource ceilings and service dependencies.
- [ ] Publish only sanitized portfolio-ready infrastructure documentation and custom code after review; do not publish personal network secrets.

## Current execution order

1. Verify Motorola Fleet telemetry and actual collector HTTP 202; confirm the scoped token and revoke/rotate temporary or exposed credentials.
2. Finish collector parsing and unattended mode, then install and test the `procd` service.
3. Secure NetPulse HTTPS, backup/retention and the MT6000 configuration.
4. Verify MT3000 and add its monitoring.
5. Stabilize virtualization/storage and centralized syslog, then deploy off-box network visibility.
6. Add DNS/remote access, NAS/PXE, and the unified dashboards as infrastructure becomes ready.

The exact order after current NetPulse work is a proposed dependency-based sequence, not a fixed requirement. Any older address, host, or service state labeled verify must be rechecked rather than assumed current.
