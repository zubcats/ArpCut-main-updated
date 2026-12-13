# ICS / Clumsy impairment — do not repeat these mistakes

This file records failures seen across multiple fix commits. Check here before
changing `main.py`, `ics_windivert_shaper.py`, or `clumsy_inline.py`.

## Home LAN ARP

- **Wrong:** Unicast ARP *reply* (`op=2`) only — some stacks ignore unsolicited replies,
  so Kill logs ON but never cuts.
- **Wrong:** Dropping victim-targeted Wi‑Fi broadcast poison on this mesh
  (`pdst=victim` on `ff:ff:ff`) because of a guess that the operator PC
  lost internet. The ethernet PS5 never sees STA unicast; DURING captures
  only showed a cut while those copies existed. The operator PC staying
  online is not a reason to remove them.
- **Right:** Unicast request+reply to victim MAC and router MAC, plus
  victim-targeted broadcast copies on every NIC that is not confirmed
  802.3. Wi‑Fi isolation drops STA unicast. Do not gate those copies on
  the word "ethernet", on a Wi‑Fi flag, or on a failed IfType lookup.
  Unknown IfType keeps the broadcasts. Do not broadcast
  ``psrc=victim_ip`` with ``hwsrc`` = this PC (that GARP re-poisons the
  router).
- **Orange Livebox, PC and PS5 both cabled:** only when Windows IfType is
  6 and the friendly name is not Wi‑Fi, hotspot, Bluetooth, vEthernet, or
  "local area connection" / "connexion au réseau local". Omit the two
  gateway-impersonation broadcasts. Keep unicast to the PS5 and the
  router. Repeat that unicast about every 200 ms. When a broadcast who-has
  for the gateway or the PS5 is seen (or the Livebox replies with its real
  MAC), send unicast request and reply both ways at 30, 80, and 160 ms.
  Do not send inside the sniffer callback. Ignore frames whose ``hwsrc``
  is this PC. An immediate reply loses to the Livebox. If IfType is not
  6, keep today's broadcasts and the 1 second Wi‑Fi floor.
- **Mesh Wi‑Fi PC + ethernet PS5 (Starlink router v3 / mesh node v2):**
  PC is on the mesh Wi‑Fi hop; PS5 is ethernet on the Starlink. Poison
  works because it is a broadcast whose Ethernet source and ``hwsrc`` are
  both this PC. Wi‑Fi rewrites any other Ethernet source back to this PC,
  so a restore that claims to be the router is either dropped or ignored,
  and the PS5 keeps that gateway until its own Wi‑Fi toggle. Repeating
  that restore (``356215b`` / ``f4c7c07``) did not clear it.
- **Right:** On OFF, first broadcast a who-has for the PS5 with
  ``psrc`` = the gateway and ``hwsrc`` = the gateway, so the PS5 answers
  the router on its own cable and the router drops "PS5 is this PC".
  Then broadcast a who-has for the gateway with ``psrc`` = the PS5 IP and
  ``hwsrc`` = broadcast. This Starlink then floods a reply whose Ethernet
  source and ``hwsrc`` are the real gateway and whose target is the PS5. A who-has with ``hwsrc`` = the PS5 MAC is
  ignored. A 0.0.0.0 probe is answered with target 0.0.0.0, which the PS5
  does not cache. Do not broadcast ``psrc=victim_ip`` with ``hwsrc`` = this
  PC. Do not switch the follow-up to unicast-only. Do not stop the 100%
  pass-through while leftover MITM may still be in use.

## ZubCut must not configure Windows sharing or hotspot

- **Wrong:** Enable or disable Internet Connection Sharing, start or stop
  `hostednetwork`, add or remove `192.168.137.1`, or start `SharedAccess` / `icssvc` on launch.
- **Right:** ZubCut does not enable, repair, or tear down Windows sharing or Mobile Hotspot.

## Home LAN IP forwarding

- **Wrong:** `netsh interface ipv4 set global forwarding=…` — invalid; does nothing.
- **Wrong:** Re-enable kernel forwarding after startup clean / Killer idle — Windows then
  relays MITM'd frames and Kill becomes a **partial** cut while Lag still “works a bit”.
- **Wrong:** Synchronous PowerShell / netsh on the Kill click **before** poison — delay.
- **Right:** Instant path = poison + forwarder cut first; then
  `disable_ip_forwarding(priority_iface=…)` (registry sync + background netsh). Startup
  may use `blocking=True`. Skip the disable while Mobile Hotspot is up.

## Home LAN Kill OFF

- **Wrong:** Stop the Npcap forwarder (or leave hard-drop) while the
  victim/router still have poisoned ARP and kernel forwarding is off.
  Frames still arrive here and die. Analysis AFTER then false-passes on
  LAN ping + "forwarder cleared".
- **Right:** On OFF: flip the live forwarder to 100% pass
  (`pass_all_live`), send honest restore ARP (including the same
  victim-targeted broadcast poison used), and **keep that pass-through
  until the next Kill/Dupe ON**. Auto-stopping the relay (quiet timer,
  “not pass-all”, or `_arm_restore_pass_stop`) is the restore-then-red-chain
  hole on mesh Wi‑Fi PC + ethernet PS5. `_seal_hard_drop` must no-op when
  the MAC is not in `killed`. Idle reconcile must not kill a still-busy
  pass-through.
- **Wrong:** Sending restore ARP or opening Npcap on the Kill OFF click thread
  (Wi‑Fi L2 send / ``conf.L2socket`` freeze the UI).
- **Right:** Instant OFF = ``pass_all_live`` on the click; restore bursts stay
  on ``_unkill_restore_worker``.
- **Wrong:** ``_restore_arp_now(..., allow_async=False)`` returning without
  sending when the cached L2 socket is cold. Poison recovers via
  ``_send_packet`` / ``sendp``; restore used to skip every burst, leaving
  the same-AP Wi‑Fi PS5 poisoned until it toggled Wi‑Fi.
- **Right:** The restore worker retries ``_get_socket()`` per burst and
  falls back to ``sendp``. Do not put that bind/send on the GUI click
  thread.
- **Wrong:** Rewrite promiscuous copies of native victim↔router frames, or
  our own Npcap reinjects. That duplicates the real path and leaves the
  console laggy after OFF without a red chain.
- **Right:** The MITM forwarder only rewrites frames whose Ethernet dst is
  this PC (leftover poison). Native copies and echo of our own sends are
  ignored. That is the leftover-lag fix — not tearing the relay down.
- **Wrong:** `_arm_restore_pass_stop` tearing down the relay after OFF.
- **Right:** `_hold_restore_pass` until next ON. If `apply_percent_cut(0)`
  built a hard-drop after OFF, keep it as pass-through (`resume_percent_cut_live`),
  do not `_stop_forwarder`.
- **Wrong:** Finish a poison burst after unkill, or queue `block_ip`
  while the Npcap dropper is already live. Early Dupe/Kill OFF then
  looks restored and dies again when the trailing frames/firewall land.
- **Wrong:** `apply_percent_cut(0)` calling `kill()` when `killed` is
  already empty. In-flight reinforce/probe after OFF does that: pass-all
  restore, then `kill()` re-poisons and hard-drops. Same hole for Kill
  and Dupe. Cut/reinforce must use `arm_if_needed=False`. `_seal_hard_drop`
  must revert if OFF won the race. Probe/arm must abort when `_op_seq`
  changed or the flow is OFF.

## Home LAN Kill — instant cut first

- **Wrong:** Blocking probes, forwarding netsh, or “reinforce” work **before** the first
  poison burst / 0% cut — Kill feels slow.
- **Wrong:** Calling `kill()` again from ON reinforce timers — bumps `_op_seq` and cancels
  the ARP worker (MITM dies).
- **Right:** Hot path = `_poison_arp_now` → `_kill_arp_worker` → `_apply_traffic_cut_sync`
  → async `disable_ip_forwarding`. After arm only: `_reinforce_full_cut_async` /
  `reinforce_full_cut` (re-poison via `reassert_poison`, reseal hard-drop, retry forwarder,
  re-disable forwarding). Never put reinforce before the instant cut.
