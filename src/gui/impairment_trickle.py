"""Wi-Fi UDP trickle: hold one UDP port on the home-LAN forwarder."""
from __future__ import annotations

from PyQt5.QtCore import QTimer

from tools.pfctl import _is_valid_ip
from tools.utils_gui import get_settings, set_settings_many
from gui.impairment_shared import (
    UI_LOG_RESTORE_FG,
    UI_LOG_VICTIM_BLOCK_FG,
)


class ImpairmentTrickleMixin:
    def _shortcut_global_trickle(self):
        if not self._app_window_is_foreground():
            return
        from PyQt5.QtWidgets import QApplication
        from gui.impairment_shared import _focus_widget_absorbs_letter_key

        if _focus_widget_absorbs_letter_key(QApplication.focusWidget()):
            return
        self.toggleUdpTrickle('shortcut_key')

    def _udp_trickle_saved_int(self, key: str, default: int, lo: int, hi: int) -> int:
        try:
            value = int(get_settings(key, default))
        except (TypeError, ValueError):
            value = default
        return max(lo, min(hi, value))

    def _apply_saved_udp_trickle_controls(self) -> None:
        port = self._udp_trickle_saved_int('udp_trickle_port', 0, 0, 65535)
        packets = self._udp_trickle_saved_int('udp_trickle_packets', 20, 0, 9999)
        interval = self._udp_trickle_saved_int('udp_trickle_interval', 1000, 1, 60000)
        widgets = (
            self.spinUdpTricklePort,
            self.spinUdpTricklePackets,
            self.spinUdpTrickleInterval,
        )
        for widget in widgets:
            widget.blockSignals(True)
        self.spinUdpTricklePort.setValue(port)
        self.spinUdpTricklePackets.setValue(packets)
        self.spinUdpTrickleInterval.setValue(interval)
        for widget in widgets:
            widget.blockSignals(False)

    def _save_udp_trickle_settings(self) -> None:
        try:
            set_settings_many(
                {
                    'udp_trickle_port': int(self.spinUdpTricklePort.value()),
                    'udp_trickle_packets': int(self.spinUdpTricklePackets.value()),
                    'udp_trickle_interval': int(self.spinUdpTrickleInterval.value()),
                    'udp_trickle_in': True,
                    'udp_trickle_out': True,
                }
            )
        except Exception:
            pass

    def _udp_trickle_spec(self) -> dict:
        return {
            'port': int(self.spinUdpTricklePort.value()),
            'inbound': True,
            'outbound': True,
            'packets': int(self.spinUdpTricklePackets.value()),
            'interval_ms': int(self.spinUdpTrickleInterval.value()),
        }

    def _udp_trickle_ui_shows_on(self, mac: str | None = None, ip: str | None = None) -> bool:
        if not getattr(self, 'udp_trickle_active', False):
            return False
        stored_mac = str(getattr(self, 'udp_trickle_device_mac', None) or '').strip()
        stored_ip = str(getattr(self, 'udp_trickle_device_ip', None) or '').strip()
        if not mac and not ip:
            return bool(stored_mac or stored_ip)
        if stored_mac and mac and stored_mac == str(mac).strip():
            return True
        if stored_ip and ip and stored_ip == str(ip).strip():
            return True
        return False

    def _updateUdpTrickleButtonState(self) -> None:
        if not hasattr(self, 'btnUdpTrickle'):
            return
        dev = self._get_selected_device() if hasattr(self, '_get_selected_device') else None
        mac = str(dev.get('mac') or '').strip() if isinstance(dev, dict) else ''
        ip = str(dev.get('ip') or '').strip() if isinstance(dev, dict) else ''
        if self._udp_trickle_ui_shows_on(mac, ip):
            port = int(self.spinUdpTricklePort.value())
            queued = self._udp_trickle_queued_count()
            text = f'■ TRICKLE {port} · {queued}'
            style = self.BUTTON_ACTIVE_STYLE
        else:
            text = 'UDP Trickle: OFF'
            style = self.BUTTON_NORMAL_STYLE
        if self.btnUdpTrickle.text() != text:
            self.btnUdpTrickle.setText(text)
        if self.btnUdpTrickle.styleSheet() != style:
            self.btnUdpTrickle.setStyleSheet(style)

    def _on_udp_trickle_settings_changed(self, *_args) -> None:
        self._save_udp_trickle_settings()
        mac = str(getattr(self, 'udp_trickle_device_mac', None) or '').strip()
        if getattr(self, 'udp_trickle_active', False) and mac:
            try:
                self.killer.update_udp_trickle(mac, **self._udp_trickle_spec())
            except Exception:
                pass
        self._updateUdpTrickleButtonState()

    def _udp_trickle_queued_count(self) -> int:
        mac = str(getattr(self, 'udp_trickle_device_mac', None) or '').strip()
        if not getattr(self, 'udp_trickle_active', False) or not mac:
            return 0
        fw = (getattr(self.killer, 'forwarders', None) or {}).get(mac)
        if fw is None or not hasattr(fw, 'udp_trickle_queued'):
            return 0
        try:
            return int(fw.udp_trickle_queued())
        except Exception:
            return 0

    def _refresh_udp_trickle_queued(self) -> None:
        if not getattr(self, 'udp_trickle_active', False):
            return
        self._updateUdpTrickleButtonState()

    def _trickle_prepare_router(self, device: dict) -> dict:
        dev = dict(device)
        self.killer.router = getattr(self.scanner, 'router', None) or self.killer.router
        self.killer.iface = self.scanner.iface
        try:
            from tools.utils import mac_address_is_usable

            if not mac_address_is_usable((getattr(self.killer, 'router', None) or {}).get('mac')):
                self._refresh_router_mac_from_system_arp()
                self.killer.router = getattr(self.scanner, 'router', None) or self.killer.router
        except Exception:
            pass
        try:
            if not self.killer.l2_socket_ready():
                self.killer.prewarm_l2_socket(join_ms=120)
        except Exception:
            pass
        return dev

    def toggleUdpTrickle(self, source='unknown') -> None:
        del source
        from tools.updater_core import is_thea_build

        if is_thea_build():
            return
        if not self.connected():
            return
        device = self._get_selected_device()
        if not device:
            self.log('No device selected', 'red')
            return
        if device.get('admin'):
            self.log('Cannot trickle admin device', UI_LOG_VICTIM_BLOCK_FG)
            return
        device = dict(device)
        mac = str(device.get('mac') or '').strip()
        ip = str(device.get('ip') or '').strip()
        if not _is_valid_ip(ip):
            self.log('Target has no IP yet — cannot trickle.', 'red')
            return
        if not mac:
            self.log('Target has no MAC yet — rescan after the console changes network.', 'red')
            return
        if self._udp_trickle_ui_shows_on(mac, ip):
            if self._ignore_duplicate_toggle_edge('trickle', mac, 'stop'):
                return
            self.stopUdpTrickle(log=True)
            return
        plan = self._impairment_plan_for(device)
        if (
            not getattr(plan, 'use_arp_mitm', False)
            or getattr(plan, 'use_windivert', False)
            or getattr(plan, 'is_ics_downstream', False)
        ):
            self.log('UDP Trickle only runs on Wi-Fi, not the hotspot.', 'red')
            return
        port = int(self.spinUdpTricklePort.value())
        if port < 1:
            self.log('Set a UDP port. Port 0 lags nothing.', 'red')
            return
        if self._ignore_duplicate_toggle_edge('trickle', mac, 'start'):
            return
        self.udp_trickle_active = True
        self.udp_trickle_device_mac = mac
        self.udp_trickle_device_ip = ip
        self._updateUdpTrickleButtonState()
        spec = self._udp_trickle_spec()
        gen = int(getattr(self, '_udp_trickle_gen', 0)) + 1
        self._udp_trickle_gen = gen

        def _arm() -> None:
            if (
                not getattr(self, 'udp_trickle_active', False)
                or int(getattr(self, '_udp_trickle_gen', 0)) != gen
            ):
                return
            try:
                dev = self._trickle_prepare_router(device)
                ok = bool(self.killer.apply_udp_trickle(dev, **spec))
            except Exception:
                ok = False
            if (
                not getattr(self, 'udp_trickle_active', False)
                or int(getattr(self, '_udp_trickle_gen', 0)) != gen
            ):
                if ok:
                    try:
                        self.killer.clear_udp_trickle(mac, flush=True)
                    except Exception:
                        pass
                return
            if not ok:
                self.udp_trickle_active = False
                self.udp_trickle_device_mac = None
                self.udp_trickle_device_ip = None
                self._updateUdpTrickleButtonState()
                self.log('UDP Trickle failed — router MAC or adapter missing', 'red')
                return
            self.udp_trickle_device_mac = str(dev.get('mac') or mac).strip()
            self.log(
                f"UDP trickle on {ip} port {spec['port']}: "
                f"{spec['packets']} every {spec['interval_ms']} ms",
                UI_LOG_VICTIM_BLOCK_FG,
            )
            self._updateUdpTrickleButtonState()

        QTimer.singleShot(0, _arm)

    def _udp_trickle_others_need_mitm(self, mac: str) -> bool:
        """True when Lag, Dupe, Percent Cut, or Kill still owns this device."""
        mac = str(mac or '').strip()
        if not mac:
            return False
        if getattr(self, 'lag_active', False) and str(getattr(self, 'lag_device_mac', None) or '') == mac:
            return True
        if getattr(self, 'dupe_active', False) and str(getattr(self, 'dupe_device_mac', None) or '') == mac:
            return True
        if getattr(self, 'percent_cut_active', False) and str(
            getattr(self, 'percent_cut_device_mac', None) or ''
        ) == mac:
            return True
        if getattr(self, 'mitm_shaping_active', False) and str(
            getattr(self, 'mitm_shaping_mac', None) or ''
        ) == mac:
            return True
        try:
            dev = self._victim_record_for_mac(mac) or {'mac': mac}
            if self._killed_profile_on(dev):
                return True
        except Exception:
            pass
        return False

    def stopUdpTrickle(self, log: bool = True) -> None:
        from tools.updater_core import is_thea_build

        if is_thea_build():
            self.udp_trickle_active = False
            return
        mac = str(getattr(self, 'udp_trickle_device_mac', None) or '').strip()
        ip = str(getattr(self, 'udp_trickle_device_ip', None) or '').strip()
        was = bool(getattr(self, 'udp_trickle_active', False)) or bool(mac)
        self._udp_trickle_gen = int(getattr(self, '_udp_trickle_gen', 0)) + 1
        self.udp_trickle_active = False
        self.udp_trickle_device_mac = None
        self.udp_trickle_device_ip = None
        try:
            self._updateUdpTrickleButtonState()
        except Exception:
            pass
        if mac:
            try:
                self.killer.clear_udp_trickle(mac, flush=True)
            except Exception:
                pass
            if not self._udp_trickle_others_need_mitm(mac):
                victim = {'mac': mac, 'ip': ip}
                try:
                    rec = self._victim_record_for_mac(mac)
                    if isinstance(rec, dict):
                        victim = dict(rec)
                        if ip and not str(victim.get('ip') or '').strip():
                            victim['ip'] = ip
                except Exception:
                    pass
                try:
                    self.killer.unkill(victim)
                except Exception:
                    pass
        try:
            self.killer.heal_local_gateway_neighbor_async(delay_s=0.4)
        except Exception:
            pass
        self._refresh_udp_trickle_queued()
        if log and was:
            shown = f' {ip}' if ip else ''
            self.log(f'UDP trickle off{shown}', UI_LOG_RESTORE_FG)
