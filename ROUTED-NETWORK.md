# Bazzite — routed libvirt network

Implementation: 2026-12-09 | Status: operational; firewall hardening and reboot validation pending.

## Objective

Restore individually addressed virtual machines on a wireless Bazzite host without relying on an Ethernet bridge or placing the VMs behind a second NAT. Keep pfSense authoritative for Internet routing, firewall policy and DNS. This is infrastructure documentation, not an offensive testing environment.

## Topology

```text
Internet
  |
MB8600 modem
  |
pfSense SG-1100 (10.10.20.1/24)
  |  Route: 10.10.30.0/24 via 10.10.20.159
MT6000 (10.10.20.2, bridged AP)
  :  Wi-Fi
Bazzite (wlan0: 10.10.20.159/24, reserved)
  |  Layer 3 forwarding (no libvirt NAT on homelab)
virbr30 (10.10.30.1/24; libvirt network: homelab)
  |-- Proxmox (10.10.30.4/24, virtio)
  `-- Parrot (10.10.30.5/24 intended, virtio)
```

| Component | Configuration | Evidence/status |
|---|---|---|
| pfSense | 10.10.20.1, default upstream router and DNS | Working |
| Bazzite | wlan0, 10.10.20.159/24 | Verified after DHCP reconnect |
| libvirt homelab | Routed, active, persistent, autostart | Verified via `virsh net-list --all` |
| virbr30 | 10.10.30.1/24 | UP with both guest interfaces attached |
| Proxmox | 10.10.30.4/24, `proxmox.home.arpa` | SSH, Internet and DNS confirmed |
| Parrot | 10.10.30.5/24 intended | Internet and DNS confirmed; exact guest IP and MAC/model to verify |
| libvirt default | virbr0, 192.168.122.1/24, NAT | Retained separately; not the homelab uplink |
| br0 | Legacy Ethernet bridge, eno1 disconnected | Retained, not used for these VMs |

## Implementation and recovery configuration

### 1. Bazzite: persistent libvirt network

The original `br0` depended on wired `eno1`. Once Bazzite moved to Wi-Fi, it had no working physical uplink. Standard client-mode Wi-Fi was not used as a transparent Ethernet bridge. The existing default NAT network also did not match Proxmox's original static LAN IP.

The following is the network XML used to create `homelab` (the active XML may also contain libvirt-generated fields):

```xml
<network>
  <name>homelab</name>
  <forward mode='route' dev='wlan0'/>
  <bridge name='virbr30'/>
  <ip address='10.10.30.1' netmask='255.255.255.0'>
    <dhcp>
      <range start='10.10.30.100' end='10.10.30.199'/>
    </dhcp>
  </ip>
</network>
```

Save as `homelab.xml` for recovery. Only define/start it if missing or inactive; do not redefine a working network blindly.

```bash
sudo virsh net-define homelab.xml
sudo virsh net-start homelab
sudo virsh net-autostart homelab
sudo virsh net-list --all
sudo virsh net-dumpxml homelab
```

In virt-manager, shut down each VM and select `homelab` as the NIC network source, with VirtIO as the device model. Preserve existing MAC addresses. Confirm with `sudo virsh domiflist proxmox` and the equivalent command for Parrot (use its actual domain name).

A bridge showing DOWN before any guests attach is not by itself a failure. Check `bridge link` and `ip -4 -br addr` once guests start.

### 2. Proxmox: management network and SSH

Back up `/etc/network/interfaces` before editing. The configured management stanza is:

```text
auto vmbr0
iface vmbr0 inet static
    address 10.10.30.4/24
    gateway 10.10.30.1
    bridge-ports nic0
    bridge-stp off
    bridge-fd 0
```

Preserve `vmbr1` and other existing interfaces. In `/etc/hosts`, map the management address to the existing node identity:

```text
127.0.0.1 localhost.localdomain localhost
10.10.30.4 proxmox.home.arpa proxmox
```

Keep standard localhost/IPv6 mappings; no Proxmox node rename was required. Resolver settings:

```text
search home.arpa
nameserver 10.10.20.1
```

Apply from the VM console with `ifreload -a` and validate `hostname -f`, `getent hosts proxmox` and `ping -c 3 10.10.30.1`.

Bazzite SSH client example (use the existing private key filename; never publish the key):

```sshconfig
Host proxmox
    HostName 10.10.30.4
    User root
    Port 22
    IdentityFile ~/.ssh/bazzite
    IdentitiesOnly yes
```

SSH via `ssh proxmox` was confirmed. Exact authentication method/key filename not independently inspected. Web management URL is expected at `https://10.10.30.4:8006`; web access and certificate identity still need testing.

### 3. pfSense: route, DHCP and DNS

| Location | Setting |
|---|---|
| System > Routing > Gateways | `BAZZITE_GW`, LAN, IPv4, 10.10.20.159; not default; monitoring disabled as instructed (verify saved options) |
| System > Routing > Static Routes | 10.10.30.0/24 via BAZZITE_GW |
| Firewall > Rules > LAN | Temporary IPv4 pass, source 10.10.30.0/24, destination any, protocol any, default gateway |
| Firewall > NAT > Outbound | Internet works; inspect actual mode and WAN translation for routed subnet before claiming exact rules |
| Services > DNS Resolver > Access Lists | `Homelab`, Allow, 10.10.30.0/24 |
| Services > DHCP Server > LAN | Main pool 10.10.20.100–158; additional pool 10.10.20.160–199 |
| DHCP Static Mappings | Bazzite active Wi-Fi MAC -> 10.10.20.159, hostname bazzite |

The previous DHCP scope was 10.10.20.100–199. Splitting it around .159 keeps the reserved gateway outside dynamic pools. The remaining 99 dynamic addresses are preserved. DNS host overrides are independent of DHCP reservations; verify internal DNS records separately.

WAN IPv6 was disabled and the WAN6 gateway removed as reported. Verify final saved state during the next review. Do not change the default IPv4 WAN gateway.

### 4. Bazzite: stable Wi-Fi identity

NetworkManager initially had no explicitly configured cloned-MAC value. The current active MAC was pinned to the active connection profile to match the pfSense reservation. There are three profiles named Mercury, so address the correct profile by UUID rather than name. Device-specific UUID and MAC values are intentionally omitted here; retrieve locally:

```bash
nmcli -f NAME,UUID,TYPE,DEVICE connection show
cat /sys/class/net/wlan0/address
nmcli -g 802-11-wireless.cloned-mac-address connection show uuid "$PROFILE_UUID"
```

Set `PROFILE_UUID` to the active Wi-Fi profile UUID and `RESERVED_MAC` to the MAC recorded in the DHCP static mapping before using this recovery command:

```bash
sudo nmcli connection modify uuid "$PROFILE_UUID" \
  802-11-wireless.cloned-mac-address "$RESERVED_MAC"
```

The setting was read back successfully (uppercase and escaped colons are normal formatting). A reconnect before pinning restored `.159`; persistence after pinning across reboot has not yet been tested. Reconnect only when local console access is available, since Wi-Fi will briefly disconnect.

## Troubleshooting record

| Symptom | Evidence / cause | Resolution |
|---|---|---|
| SSH: No route to host | Proxmox still had LAN IP while attached to default NAT; ARP on wlan0 failed | Created routed network and moved guest to homelab |
| Gateway ping failed after guest IP change | `domiflist` still showed `br0`, and virbr30 was DOWN | Applied correct NIC source in virt-manager |
| IP pings worked, DNS failed | `dig @10.10.20.1 google.com` returned `REFUSED`, recursion unavailable | Allowed routed subnet in Unbound ACL; both guests later confirmed DNS |
| Both guests lost Internet again | Bazzite DHCP address became 10.10.20.102; route still pointed to .159 | Corrected missing MAC in static mapping, reconnected Wi-Fi, verified .159 and guest connectivity |
| NetworkManager duplicate-name warning | Three Mercury profiles | Used active UUID; verified persistent cloned-MAC setting |

## Validation

On Bazzite:

```bash
ip -4 -br addr
ip route
sudo virsh net-list --all
sudo virsh domiflist proxmox
bridge link
sysctl net.ipv4.ip_forward
ssh proxmox
```

On each guest:

```bash
ip -4 -br addr
ip route
ping -c 3 10.10.30.1
ping -c 3 1.1.1.1
ping -c 3 google.com
```

On Proxmox, additionally run `dig @10.10.20.1 google.com +time=2 +tries=1`. If IP works but DNS returns REFUSED, inspect Unbound ACL and rule order before changing upstream DNS. If both guests lose Internet, check Bazzite's `.159` address before modifying guest settings.

## Security boundary and remaining work

The routed network is not an isolation boundary between all guests. Traffic between guests on the same bridge, traffic to Bazzite itself, and potentially same-LAN forwarding paths do not necessarily traverse pfSense. The temporary LAN rule is broad. Do not rely on it to isolate Parrot or authorize offensive traffic against household devices. Use a separate isolated lab network for offensive exercises, with explicit egress controls as needed.

- [x] Restore Proxmox management and SSH.
- [x] Verify both guests can ping external IPv4 addresses and resolve public names after DHCP correction (user-confirmed).
- [x] Pin Wi-Fi MAC in active NetworkManager profile and read back setting.
- [ ] Verify exact Parrot IP, NIC model and intended static configuration.
- [ ] Verify after reboot/reconnect: .159 reservation, network autostart, forwarding, SSH and both guests' Internet/DNS.
- [ ] Verify management access from a separate physical LAN client; verify Proxmox web UI and TLS.
- [ ] Inspect pfSense outbound NAT and actual LAN rule order; replace temporary broad pass with reviewed least-privilege policy, and test DNS enforcement and isolation.
- [ ] Review Bazzite host forwarding and input rules; separate untrusted lab guests from management services before testing.
- [ ] Add/verify DNS host records for routed guests.
- [ ] Guest tools: user installing; verify QEMU guest agent in guests and enable corresponding virt-manager channel/agent integration as appropriate.
- [ ] Export sanitized config examples and retain private recovery backups off-repository; review before publishing.

## Rollback

Retain console access and private backups of pfSense configuration, VM XML, network XML, NetworkManager profile and Proxmox network/hosts files. To return to the previous wired design, first verify a functioning Ethernet uplink on `br0`; the old bridge alone is not a working fallback. Alternatively, use the default NAT network with a matching 192.168.122.0/24 guest configuration, accepting loss of direct LAN addressing unless additional access is configured. Move or shut down guests before stopping/removing the routed network. Remove pfSense route, gateway, ACL and temporary rule only after dependencies have been migrated; preserve the working household network. No rollback was performed tonight.
