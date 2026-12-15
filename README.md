# Raspberry Pi Zero 2 W - Offline Polish Wikipedia Hotspot

A portable offline Wikipedia hotspot. Connect to the open WiFi network
"Wikipedia" and a captive portal automatically opens Polish Wikipedia
served by Kiwix. No internet required after setup.

Kiwix's own ready-made answer to this is [Kiwix Hotspot](https://get.kiwix.org/en/solutions/hotspots/kiwix-hotspot/),
a Raspberry Pi 5 device with its own system and an admin panel. This is a minimal do-it-yourself
take on the idea: a Raspberry Pi Zero 2 W, stock Raspberry Pi OS and one Ansible playbook.

## How It Works

```
[Phone/Laptop] --WiFi--> [hostapd: open AP "Wikipedia"]
                              |
                          [dnsmasq: ALL DNS -> 192.168.4.1]
                              |
                          [nginx :80 -> redirect to kiwix-serve :8080]
                              |
                          [kiwix-serve :8080 -> Polish Wikipedia ZIM]
```

1. Device connects to open WiFi "Wikipedia"
2. dnsmasq resolves ALL DNS queries to 192.168.4.1
3. OS captive portal detection triggers popup browser
4. nginx catches HTTP requests, redirects to Kiwix on port 8080
5. User browses Polish Wikipedia offline

## Hardware

| Item | Notes |
|------|-------|
| Raspberry Pi Zero 2 W | 512 MB RAM, BCM43436 WiFi |
| 256 GB microSD card | ~49 GB used by ZIM + OS |
| USB power supply | 5V micro-USB |
| USB Ethernet adapter | For internet during setup only |
| Micro-USB OTG cable | Connects Ethernet adapter to Pi's data port |

The Pi has only one WiFi chip (used as the AP). Internet during setup
comes via USB Ethernet. Remove after setup; re-attach for maintenance.

## Step 1: Flash Raspberry Pi OS

Download **Raspberry Pi OS Lite (64-bit)** — the Trixie (Debian 13) release:

https://www.raspberrypi.com/software/

Use **Raspberry Pi Imager** to flash to the microSD card. In Imager's
settings (gear icon), configure:

- **Enable SSH** with password authentication
- **Set username/password** (e.g., `pi` / your chosen password)
- **Do NOT configure WiFi** — wlan0 will be used as an access point

## Step 2: Boot with USB Ethernet

1. Insert the flashed microSD into the Pi
2. Plug USB Ethernet adapter into the Pi's **data** micro-USB port
   (via OTG cable)
3. Connect the Ethernet adapter to your router/switch with a cable
4. Power on the Pi via the **power** micro-USB port
5. Wait ~60 seconds for it to boot

## Step 3: Find the Pi's IP Address

Option A — check your router's DHCP lease table.

Option B — scan the network:

```bash
nmap -sn 192.168.1.0/24
```

Option C — if you have mDNS:

```bash
ping raspberrypi.local
```

Verify SSH works:

```bash
ssh pi@<ip-address>
```

## Step 4: Install Ansible (on your computer)

```bash
# Debian/Ubuntu
sudo apt install ansible

# or via pip
pip install ansible
```

## Step 5: Configure and Run the Playbook

Clone or copy this project to your computer, then edit the inventory:

```bash
cd wikipedia-hotspot/
```

Edit `inventory.ini` — replace `192.168.1.100` with your Pi's actual IP:

```ini
[wiki_pi]
192.168.1.100
```

Run the playbook:

```bash
ansible-playbook -i inventory.ini playbook.yml --ask-pass
```

Enter the Pi's SSH password when prompted.

**This will take a while** — the Polish Wikipedia ZIM file is ~49 GB.
Everything else completes in minutes. The playbook is idempotent: if
the download is interrupted, re-run and it will skip already-completed
steps.

## Step 6: Verify

After the Pi reboots at the end of the playbook:

### From a phone or laptop

1. Scan WiFi networks — "Wikipedia" should appear (open, no password)
2. Connect to it
3. Phone should auto-popup the captive portal with Wikipedia
4. If no popup: open any HTTP URL (e.g., `http://example.com`)
5. Browse Polish Wikipedia offline

### Via SSH (through USB Ethernet)

```bash
ssh pi@<ip-address>

# Check all services are running
sudo systemctl status hostapd dnsmasq nginx kiwix

# Verify AP is broadcasting
iw dev wlan0 info

# Test Kiwix
curl http://localhost:8080/

# Test nginx redirect
curl -I http://localhost/
```

## Troubleshooting

### Services not starting

```bash
journalctl -u hostapd -u dnsmasq -u nginx -u kiwix --no-pager -n 50
```

### No WiFi network visible

```bash
# Is hostapd running?
sudo systemctl status hostapd

# Is wlan0 in AP mode?
iw dev wlan0 info

# Check for driver issues
dmesg | grep -i wlan
```

### Captive portal not triggering

```bash
# Check DHCP leases (is your device getting an IP?)
cat /var/lib/misc/dnsmasq.leases

# Test DNS redirect
dig @192.168.4.1 google.com

# Test nginx redirect
curl -I http://192.168.4.1/
```

### NetworkManager interfering with wlan0

```bash
# Verify NM is not managing wlan0
nmcli device status
# wlan0 should show "unmanaged"

# If it shows "connected" or "disconnected", restart NM
sudo systemctl restart NetworkManager
```

### Re-running the playbook

The playbook is safe to re-run. It skips the ZIM download if the file
already exists. All config files are overwritten cleanly.

```bash
ansible-playbook -i inventory.ini playbook.yml --ask-pass
```

## Trixie-Specific Notes

This playbook targets **Raspberry Pi OS Lite (64-bit)** based on
**Debian Trixie (13)**, released October 2025. Key differences from
older guides:

| Component | Old (Bookworm and earlier) | Trixie |
|-----------|---------------------------|--------|
| Network management | `dhcpcd` | **NetworkManager** |
| Static IP config | `/etc/dhcpcd.conf` | **systemd-networkd** `.network` file |
| hostapd config path | `/etc/default/hostapd` | **Deprecated** — systemd unit reads `/etc/hostapd/hostapd.conf` directly |
| Swap | `dphys-swapfile` | **rpi-swap** (zram-based, better for SD card) |

## Resource Usage

| Component | RAM | Disk |
|-----------|-----|------|
| Raspberry Pi OS Lite | ~100 MB | ~2 GB |
| hostapd + dnsmasq | ~10 MB | minimal |
| nginx | ~5 MB | minimal |
| kiwix-serve | ~50-100 MB | minimal |
| Polish Wikipedia ZIM | — | ~49 GB |
| zram swap | compressed in RAM | — |
| **Total** | ~170-220 MB / 512 MB | ~52 GB / 256 GB |

## HTTPS Limitation

Modern HTTPS sites will show certificate errors since we can't
intercept TLS. This is expected — the captive portal popup uses HTTP,
and all Kiwix navigation stays on HTTP.

## Tests

The tests check that the playbook and the files it deploys agree with each other: the Pi's
address, the Kiwix port, the Wi-Fi interface and the DHCP pool. On every push GitHub Actions
also runs `ansible-playbook --syntax-check`, `dnsmasq --test` and `nginx -t` on them.

```bash
pip install pyyaml
python3 -m unittest discover -s tests -t .
```
