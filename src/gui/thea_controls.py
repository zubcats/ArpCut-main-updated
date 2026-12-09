"""Thea channel: Livebox block/unblock for Kill, Lag, and Dupe."""
from __future__ import annotations

import threading

from PyQt5.QtCore import QTimer, pyqtSignal

from gui.impairment_shared import UI_LOG_RESTORE_FG, UI_LOG_VICTIM_BLOCK_FG
from networking.livebox_access import LiveboxClient, canonical_mac


class TheaControlsMixin:
    thea_log_line = pyqtSignal(str, str)

    def _apply_thea_surface(self) -> None:
        from tools.updater_core import is_thea_build

        if not is_thea_build():
            return
        if getattr(self, '_thea_surface_done', False):
            return
        self._thea_surface_done = True
        self._thea_ensure()
        for layout_name in ('lagDirRow', 'dupeDirRow'):
            layout = getattr(self, layout_name, None)
            if layout is None:
                continue
            for index in range(layout.count()):
                item = layout.itemAt(index)
                widget = item.widget() if item is not None else None
                if widget is not None:
                    widget.hide()
        for name in (
            'groupPercentCutInline',
            'groupInlineReserve',
            'btnPercentCut',
            'btnUdpTrickle',
        ):
            widget = getattr(self, name, None)
            if widget is not None:
                widget.hide()
        tips = (
            ('btnKill', 'Block this device on the Livebox while Kill is on.'),
            ('btnLagSwitch', 'Block for the lag time, allow for the normal time, and repeat.'),
            ('btnDupe', 'Block for the duration, then allow again.'),
        )
        for name, tip in tips:
            widget = getattr(self, name, None)
            if widget is not None:
                widget.setToolTip(tip)

    def _thea_ensure(self) -> None:
        if getattr(self, '_thea_ready', False):
            return
        self._thea_ready = True
        self._thea_lock = threading.Lock()
        self._thea_pending = None
        self._thea_busy = False
        self._thea_kill_mac = ''
        self._thea_lag_on = False
        self._thea_lag_mac = ''
        self._thea_lag_blocking = False
        self._thea_dupe_on = False
        self._thea_dupe_mac = ''
        self._thea_dupe_gen = 0
        self._thea_client_obj = None
        self._thea_lag_timer = QTimer(self)
        self._thea_lag_timer.setSingleShot(True)
        self._thea_lag_timer.timeout.connect(self._thea_lag_tick)
        try:
            self.thea_log_line.connect(self._thea_on_log)
        except Exception:
            pass

    def _thea_on_log(self, message: str, color: str) -> None:
        try:
            self.log(str(message), color or 'red')
        except Exception:
            pass

    def _thea_password(self) -> str:
        try:
            from tools.utils_gui import get_settings

            return str(get_settings('livebox_admin_password') or '')
        except Exception:
            return ''

    def _thea_host(self) -> str:
        try:
            from tools.utils import get_gateway_ip

            iface = getattr(self, 'iface', None)
            if iface is None:
                scanner = getattr(self, 'scanner', None)
                iface = getattr(scanner, 'iface', None)
            name = getattr(iface, 'name', None) or iface
            ip = str(get_gateway_ip(name) or '').strip() if name else ''
            if ip:
                return ip
        except Exception:
            pass
        return '192.168.1.1'

    def _thea_ms(self, spin, fallback: int) -> int:
        try:
            return max(50, int(spin.value()))
        except Exception:
            return fallback

    def _thea_mac_from(self, device, admin_message: str) -> str:
        self._thea_ensure()
        if not isinstance(device, dict):
            device = self._get_selected_device()
        if not device:
            self.log('No device selected', 'red')
            return ''
        if device.get('admin'):
            self.log(admin_message, UI_LOG_VICTIM_BLOCK_FG)
            return ''
        mac = canonical_mac(device.get('mac'))
        if not mac:
            self.log('Target has no MAC yet — rescan.', 'red')
            return ''
        if not self._thea_password().strip():
            self.log('Set the Livebox admin password in Settings.', 'red')
            return ''
        return mac

    def _thea_request(self, mac: str, blocked: bool) -> None:
        self._thea_ensure()
        mac = canonical_mac(mac)
        password = self._thea_password()
        if not mac or not password.strip():
            return
        with self._thea_lock:
            self._thea_pending = (mac, bool(blocked), password, self._thea_host())
            start = not self._thea_busy
            self._thea_busy = True
        if start:
            threading.Thread(
                target=self._thea_worker,
                name='zubcut-thea-livebox',
                daemon=True,
            ).start()

    def _thea_worker(self) -> None:
        while True:
            with self._thea_lock:
                pending = self._thea_pending
                self._thea_pending = None
                if pending is None:
                    self._thea_busy = False
                    return
            mac, blocked, password, host = pending
            client = getattr(self, '_thea_client_obj', None)
            if (
                client is None
                or client.host != host
                or client.password != password
            ):
                client = LiveboxClient(host, password)
                self._thea_client_obj = client
            try:
                client.set_internet(mac, blocked)
            except Exception as exc:
                message = str(exc).strip() or 'Livebox request failed.'
                try:
                    self.thea_log_line.emit(message, 'red')
                except Exception:
                    pass

    def _thea_clear_modes(self, keep_mac: str = '') -> None:
        self._thea_ensure()
        previous = []
        if self._thea_kill_mac and self._thea_kill_mac != keep_mac:
            previous.append(self._thea_kill_mac)
        if self._thea_lag_on and self._thea_lag_mac and self._thea_lag_mac != keep_mac:
            previous.append(self._thea_lag_mac)
        if self._thea_dupe_on and self._thea_dupe_mac and self._thea_dupe_mac != keep_mac:
            previous.append(self._thea_dupe_mac)
        self._thea_kill_mac = ''
        self._thea_lag_on = False
        self._thea_lag_blocking = False
        self._thea_dupe_on = False
        self._thea_dupe_gen = int(getattr(self, '_thea_dupe_gen', 0)) + 1
        try:
            self._thea_lag_timer.stop()
        except Exception:
            pass
        self._thea_paint_idle()
        for mac in dict.fromkeys(previous):
            self._thea_request(mac, False)

    def _thea_paint_idle(self) -> None:
        if getattr(self, 'btnKill', None) is not None and not getattr(self, '_thea_kill_mac', ''):
            self.btnKill.setText('Kill: OFF')
            self.btnKill.setStyleSheet(self.BUTTON_NORMAL_STYLE)
        if getattr(self, 'btnLagSwitch', None) is not None and not getattr(self, '_thea_lag_on', False):
            self.btnLagSwitch.setText('Lag Switch')
            self.btnLagSwitch.setStyleSheet(self.BUTTON_NORMAL_STYLE)
        if getattr(self, 'btnDupe', None) is not None and not getattr(self, '_thea_dupe_on', False):
            self.btnDupe.setText('Dupe')
            self.btnDupe.setStyleSheet(self.BUTTON_NORMAL_STYLE)

    def _thea_release_all(self) -> None:
        self._thea_ensure()
        macs = []
        if self._thea_kill_mac:
            macs.append(self._thea_kill_mac)
        if self._thea_lag_on and self._thea_lag_mac:
            macs.append(self._thea_lag_mac)
        if self._thea_dupe_on and self._thea_dupe_mac:
            macs.append(self._thea_dupe_mac)
        self._thea_kill_mac = ''
        self._thea_lag_on = False
        self._thea_lag_blocking = False
        self._thea_dupe_on = False
        self._thea_dupe_gen = int(getattr(self, '_thea_dupe_gen', 0)) + 1
        try:
            self._thea_lag_timer.stop()
        except Exception:
            pass
        self._thea_paint_idle()
        for mac in dict.fromkeys(macs):
            self._thea_request(mac, False)

    def _thea_toggle_kill(self) -> None:
        self._thea_ensure()
        if self._thea_kill_mac:
            mac = self._thea_kill_mac
            self._thea_kill_mac = ''
            self._thea_paint_idle()
            self._thea_request(mac, False)
            self.log('Kill OFF', UI_LOG_RESTORE_FG)
            return
        mac = self._thea_mac_from(None, 'Cannot kill admin device')
        if not mac:
            return
        self._thea_clear_modes(keep_mac=mac)
        self._thea_kill_mac = mac
        self.btnKill.setText('■ KILL: ON')
        self.btnKill.setStyleSheet(self.BUTTON_ACTIVE_STYLE)
        self._thea_request(mac, True)
        self.log('Kill ON', UI_LOG_VICTIM_BLOCK_FG)

    def _thea_start_lag(self, device) -> None:
        self._thea_ensure()
        mac = self._thea_mac_from(device, 'Cannot lag admin device')
        if not mac:
            return
        self._thea_clear_modes(keep_mac=mac)
        self._thea_lag_on = True
        self._thea_lag_mac = mac
        self._thea_lag_blocking = True
        self.btnLagSwitch.setText('■ LAGGING')
        self.btnLagSwitch.setStyleSheet(self.BUTTON_ACTIVE_STYLE)
        block_ms = self._thea_ms(getattr(self, 'lagSpinMain', None), 1000)
        self._thea_lag_timer.start(block_ms)
        self._thea_request(mac, True)
        self.log('Lag switch ON', UI_LOG_VICTIM_BLOCK_FG)

    def _thea_stop_lag(self, unblock: bool = True) -> None:
        self._thea_ensure()
        if not self._thea_lag_on:
            return
        mac = self._thea_lag_mac
        self._thea_lag_on = False
        self._thea_lag_blocking = False
        try:
            self._thea_lag_timer.stop()
        except Exception:
            pass
        self._thea_paint_idle()
        if unblock and mac:
            self._thea_request(mac, False)
        self.log('Lag switch OFF', UI_LOG_RESTORE_FG)

    def _thea_lag_tick(self) -> None:
        if not getattr(self, '_thea_lag_on', False):
            return
        self._thea_lag_blocking = not self._thea_lag_blocking
        if self._thea_lag_blocking:
            delay = self._thea_ms(getattr(self, 'lagSpinMain', None), 1000)
            blocked = True
        else:
            delay = self._thea_ms(getattr(self, 'normalSpinMain', None), 1000)
            blocked = False
        self._thea_lag_timer.start(delay)
        self._thea_request(self._thea_lag_mac, blocked)

    def _thea_start_dupe(self, device, duration_ms) -> None:
        self._thea_ensure()
        mac = self._thea_mac_from(device, 'Cannot dupe admin device')
        if not mac:
            return
        self._thea_clear_modes(keep_mac=mac)
        self._thea_dupe_on = True
        self._thea_dupe_mac = mac
        self._thea_dupe_gen = int(getattr(self, '_thea_dupe_gen', 0)) + 1
        generation = self._thea_dupe_gen
        try:
            duration = max(50, int(duration_ms))
        except (TypeError, ValueError):
            duration = self._thea_ms(getattr(self, 'dupeSpinMain', None), 1000)
        self.btnDupe.setText('■ DUPE')
        self.btnDupe.setStyleSheet(self.BUTTON_ACTIVE_STYLE)
        self._thea_request(mac, True)
        self.log('Dupe ON', UI_LOG_VICTIM_BLOCK_FG)
        QTimer.singleShot(duration, lambda gen=generation: self._thea_dupe_finish(gen))

    def _thea_dupe_finish(self, generation: int) -> None:
        if generation != getattr(self, '_thea_dupe_gen', None) or not getattr(self, '_thea_dupe_on', False):
            return
        self._thea_stop_dupe(unblock=True, message='Dupe finished')

    def _thea_stop_dupe(self, unblock: bool = True, message: str = 'Dupe OFF') -> None:
        self._thea_ensure()
        if not self._thea_dupe_on:
            self._thea_dupe_gen = int(getattr(self, '_thea_dupe_gen', 0)) + 1
            return
        mac = self._thea_dupe_mac
        self._thea_dupe_on = False
        self._thea_dupe_gen = int(getattr(self, '_thea_dupe_gen', 0)) + 1
        self._thea_paint_idle()
        if unblock and mac:
            self._thea_request(mac, False)
        self.log(message, UI_LOG_RESTORE_FG)
