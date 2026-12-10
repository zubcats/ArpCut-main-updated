# ZubCut product architecture

**ZubCut** is a Windows desktop network control app for game-console testing on the home LAN.

**Author / product:** ZubOnTop  
**Supported platform:** Windows 10/11, elevated (Administrator)

---

## What you use it for

| Goal | How |
|------|-----|
| Console on home router LAN | ARP MITM + firewall (`killer.py`, `pfctl.py`) |
| Licensed distribution | `license_offline` + Cloudflare sign-in worker |

---

## Core modules

| Module | Responsibility |
|--------|----------------|
| `networking/device_table.py` | Device list |
| `networking/killer.py` | ARP spoof + MITM forwarder |
| `networking/scanner.py` | Discovery (ARP/ping) |
| `gui/main.py` (`ZubCutApp`) | UI, `_apply_victim_block` / `_clear_victim_block` |
| `tools/IMPAIRMENT_RULES.md` | Regression guardrails |

---

## Impairment routing

Kill, Lag, Dupe, Percent Cut, and Advanced Lag use ARP MITM, firewall rules, and the MITM forwarder.

---

## User-visible features

- Scan table, Kill, Lag, Dupe, Percent Cut, Advanced Lag, UDP Trickle  
- Settings, traffic monitor, nicknames, remember kill  
- Updater (stable / experimental), optional license sign-in  
