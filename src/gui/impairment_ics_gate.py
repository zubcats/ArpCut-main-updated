"""LAN ARP release shared by Kill, Lag, Dupe, and Percent Cut."""
from __future__ import annotations

from gui.impairment_shared import _bg_unblock_ip


class ImpairmentIcsGateMixin:
    def _ics_windivert_busy(self, mac: str | None = None) -> bool:
        return False

    def _stop_ics_lag_gate(self, join_timeout: float = 0.12) -> None:
        return

    def _ics_gate_matches_device(self, device) -> bool:
        return False

    def _ics_gate_allow_traffic(self, gate=None) -> None:
        return

    def _ics_teardown_gate_if_idle(self, mac: str | None = None) -> None:
        return

    def _ics_emergency_release(self, device, *, heal: bool = True) -> None:
        return

    def _clear_ics_client_block(self, device, *, pause_only: bool = False) -> bool:
        return False

    def _apply_ics_client_block(self, device, direction='both', **kwargs) -> bool:
        return False

    def _ensure_ics_lag_gate(self, device, direction='both', **kwargs) -> bool:
        return False

    def _ics_apply_percent_cut_windivert(self, device, cut_pct: int) -> bool:
        return False

    def _ics_apply_advanced_shaping_windivert(self, device, **kwargs) -> bool:
        return False

    def _release_victim_arp_mitm_stack(self, device, *, refresh_context: bool = True) -> None:
        """Drop LAN ARP MITM, forwarder, and firewall for this victim."""
        if not isinstance(device, dict):
            return
        device = self._device_with_plan_ip(dict(device))
        if refresh_context:
            try:
                self._ensure_network_context_for_victim(device, fast=True)
            except Exception:
                pass
        try:
            from tools.utils import good_mac

            target_mac = good_mac(str(device.get('mac') or ''))
        except Exception:
            target_mac = str(device.get('mac') or '').strip()
        ips = self._victim_teardown_ips(device)
        victims: list[dict] = []
        primary = self._victim_record_for_mac(target_mac) or device
        if isinstance(primary, dict):
            victims.append(primary)
        for entry in list((self.killer.killed or {}).values()):
            if not isinstance(entry, dict):
                continue
            try:
                from tools.utils import good_mac as _gm

                emac = _gm(str(entry.get('mac') or ''))
            except Exception:
                emac = str(entry.get('mac') or '').strip()
            eip = str(entry.get('ip') or '').strip()
            if (target_mac and emac == target_mac) or (eip and eip in ips):
                if entry not in victims:
                    victims.append(entry)
        self._console_sibling_victims(device, victims)
        for ip in ips:
            _bg_unblock_ip(ip)
        seen: set[str] = set()
        for victim in victims:
            mac = str(victim.get('mac') or '').strip()
            if not mac or mac in seen:
                continue
            seen.add(mac)
            try:
                self.killer.unkill(victim, ics_mode=False)
            except Exception:
                pass
            try:
                self.killer.reinforce_restore(victim, ics_mode=False)
            except Exception:
                pass
