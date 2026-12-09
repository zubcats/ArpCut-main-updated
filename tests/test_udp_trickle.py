"""Wi-Fi UDP trickle: hold one UDP port and release a fixed count each interval."""
from __future__ import annotations

import os
import sys
import unittest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_SRC = os.path.join(_ROOT, 'src')
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)


def _forwarder():
    from networking.forwarder import MitmForwarder

    fw = MitmForwarder()
    fw.running = False
    fw._trickle_thread_disabled = True
    return fw


class TestUdpTrickleQueue(unittest.TestCase):
    def test_only_matching_udp_port_is_held(self) -> None:
        fw = _forwarder()
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=1, interval_ms=100
        )
        self.assertTrue(fw.offer_udp_trickle('out', 50000, 3074, b'game'))
        self.assertTrue(fw.offer_udp_trickle('in', 3074, 50000, b'reply'))
        self.assertFalse(fw.offer_udp_trickle('out', 50000, 3075, b'other'))
        self.assertEqual(fw.udp_trickle_queued(), 2)

    def test_direction_checkboxes_skip_the_other_way(self) -> None:
        fw = _forwarder()
        fw.configure_udp_trickle(
            port=3074, inbound=False, outbound=True, packets=1, interval_ms=100
        )
        self.assertTrue(fw.offer_udp_trickle('out', 9, 3074, b'out'))
        self.assertFalse(fw.offer_udp_trickle('in', 3074, 9, b'in'))
        self.assertEqual(fw.udp_trickle_queued(), 1)

    def test_port_zero_holds_nothing(self) -> None:
        fw = _forwarder()
        fw.configure_udp_trickle(
            port=0, inbound=True, outbound=True, packets=1, interval_ms=100
        )
        self.assertFalse(fw.offer_udp_trickle('out', 1, 3074, b'x'))
        self.assertEqual(fw.udp_trickle_queued(), 0)
        self.assertFalse(fw.udp_trickle_enabled)

    def test_releases_packet_count_each_interval(self) -> None:
        fw = _forwarder()
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=2, interval_ms=100
        )
        for i in range(5):
            fw.offer_udp_trickle('out', 1, 3074, bytes([i]))
        self.assertEqual(fw._trickle_take_due(1_000), [])
        self.assertEqual(fw._trickle_take_due(1_099), [])
        released = fw._trickle_take_due(1_100)
        self.assertEqual(released, [bytes([0]), bytes([1])])
        self.assertEqual(fw.udp_trickle_queued(), 3)
        self.assertEqual(fw._trickle_take_due(1_200), [bytes([2]), bytes([3])])

    def test_stall_does_not_dump_the_whole_queue(self) -> None:
        fw = _forwarder()
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=1, interval_ms=100
        )
        for i in range(80):
            fw.offer_udp_trickle('out', 1, 3074, bytes([i]))
        self.assertEqual(fw._trickle_take_due(5_000), [])
        released = fw._trickle_take_due(5_000 + 8_000)
        self.assertEqual(len(released), 50)
        self.assertEqual(fw.udp_trickle_queued(), 30)

    def test_clear_sends_what_was_held(self) -> None:
        fw = _forwarder()
        sent: list[bytes] = []
        fw._send_raw = sent.append
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=1, interval_ms=100
        )
        fw.offer_udp_trickle('out', 1, 3074, b'held')
        fw.clear_udp_trickle(flush=True)
        self.assertEqual(sent, [b'held'])
        self.assertEqual(fw.udp_trickle_queued(), 0)
        self.assertFalse(fw.udp_trickle_enabled)

    def test_pass_all_leaves_the_trickle_queue_alone(self) -> None:
        fw = _forwarder()
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=1, interval_ms=100
        )
        fw.offer_udp_trickle('out', 1, 3074, b'held')
        fw.pass_all_live()
        self.assertTrue(fw.udp_trickle_enabled)
        self.assertEqual(fw.udp_trickle_queued(), 1)

    def test_stop_flushes_before_the_socket_goes_away(self) -> None:
        fw = _forwarder()
        sent: list[bytes] = []
        fw._send_raw = sent.append
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=1, interval_ms=100
        )
        fw.offer_udp_trickle('out', 1, 3074, b'bye')
        fw.stop()
        self.assertEqual(sent, [b'bye'])
        self.assertEqual(fw.udp_trickle_queued(), 0)


class TestUdpTrickleOnForwarder(unittest.TestCase):
    def test_matching_udp_is_held_and_other_traffic_is_sent(self) -> None:
        from scapy.all import IP, TCP, UDP, Ether

        fw = _forwarder()
        fw.running = True
        fw.victim = {'ip': '10.0.0.8', 'mac': 'aa:aa:aa:aa:aa:aa'}
        fw.router = {'ip': '10.0.0.1', 'mac': 'bb:bb:bb:bb:bb:bb'}
        fw.my_mac = 'cc:cc:cc:cc:cc:cc'
        sent: list = []
        fw._send = sent.append
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=1, interval_ms=1000
        )

        def _frame(payload):
            return Ether(src='aa:aa:aa:aa:aa:aa', dst='cc:cc:cc:cc:cc:cc') / IP(
                src='10.0.0.8', dst='8.8.8.8'
            ) / payload

        fw._process_packet(_frame(UDP(sport=40000, dport=3074) / b'game'))
        fw._process_packet(_frame(UDP(sport=40000, dport=53) / b'dns'))
        fw._process_packet(_frame(TCP(sport=1234, dport=443) / b'web'))
        self.assertEqual(fw.udp_trickle_queued(), 1)
        self.assertEqual(len(sent), 2)

    def test_raw_udp_header_is_held_like_clumzy(self) -> None:
        """Clumzy reads the UDP header even when the packet is not a decoded UDP layer."""
        import struct

        from scapy.all import IP, Ether, Raw

        fw = _forwarder()
        fw.running = True
        fw.victim = {'ip': '10.0.0.8', 'mac': 'aa:aa:aa:aa:aa:aa'}
        fw.router = {'ip': '10.0.0.1', 'mac': 'bb:bb:bb:bb:bb:bb'}
        fw.my_mac = 'cc:cc:cc:cc:cc:cc'
        fw.pass_from_victim_pct = 0
        sent: list = []
        fw._send = sent.append
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=20, interval_ms=1000
        )
        header = struct.pack('!HHHH', 40000, 3074, 12, 0) + b'game'
        pkt = Ether(src='aa:aa:aa:aa:aa:aa', dst='cc:cc:cc:cc:cc:cc') / IP(
            src='10.0.0.8', dst='8.8.8.8', proto=17
        ) / Raw(header)
        fw._process_packet(pkt)
        self.assertEqual(fw.udp_trickle_queued(), 1)
        self.assertEqual(sent, [])

    def test_other_udp_is_forwarded_even_when_the_relay_would_drop(self) -> None:
        from scapy.all import IP, TCP, UDP, Ether

        fw = _forwarder()
        fw.running = True
        fw.victim = {'ip': '10.0.0.8', 'mac': 'aa:aa:aa:aa:aa:aa'}
        fw.router = {'ip': '10.0.0.1', 'mac': 'bb:bb:bb:bb:bb:bb'}
        fw.my_mac = 'cc:cc:cc:cc:cc:cc'
        fw.drop_from_victim = True
        fw.drop_to_victim = True
        fw.pass_from_victim_pct = 0
        fw.pass_to_victim_pct = 0
        sent: list = []
        fw._send = sent.append
        fw.configure_udp_trickle(
            port=3074, inbound=True, outbound=True, packets=20, interval_ms=1000
        )

        def _out(payload):
            return Ether(src='aa:aa:aa:aa:aa:aa', dst='cc:cc:cc:cc:cc:cc') / IP(
                src='10.0.0.8', dst='8.8.8.8'
            ) / payload

        def _in(payload):
            return Ether(src='bb:bb:bb:bb:bb:bb', dst='cc:cc:cc:cc:cc:cc') / IP(
                src='8.8.8.8', dst='10.0.0.8'
            ) / payload

        fw._process_packet(_out(UDP(sport=40000, dport=3074) / b'game'))
        fw._process_packet(_out(UDP(sport=40000, dport=53) / b'dns'))
        fw._process_packet(_out(TCP(sport=1234, dport=443) / b'web'))
        fw._process_packet(_in(UDP(sport=3075, dport=50000) / b'other'))
        self.assertEqual(fw.udp_trickle_queued(), 1)
        self.assertEqual(len(sent), 3)


class TestUdpTrickleKiller(unittest.TestCase):
    def test_live_forwarder_is_configured_without_restart(self) -> None:
        from networking.forwarder import MitmForwarder
        from networking.killer import Killer

        killer = Killer.__new__(Killer)
        killer.forwarders = {}
        killer.killed = {'aa': {'mac': 'aa', 'ip': '10.0.0.8'}}
        killer._udp_trickle_by_mac = {}
        fw = MitmForwarder()
        fw.running = True
        fw._trickle_thread_disabled = True
        killer.forwarders['aa'] = fw
        calls: list[str] = []
        killer.kill = lambda *args, **kwargs: calls.append('kill')
        killer.apply_percent_cut = lambda *args, **kwargs: calls.append('cut')
        ok = killer.apply_udp_trickle(
            {'mac': 'aa', 'ip': '10.0.0.8'},
            port=3074,
            inbound=True,
            outbound=False,
            packets=4,
            interval_ms=250,
        )
        self.assertTrue(ok)
        self.assertEqual(calls, [])
        self.assertEqual(fw.udp_trickle_port, 3074)
        self.assertTrue(fw.udp_trickle_inbound)
        self.assertFalse(fw.udp_trickle_outbound)
        self.assertEqual(fw.udp_trickle_packets, 4)
        self.assertEqual(fw.udp_trickle_interval_ms, 250)

    def test_idle_restore_forwarder_rearms_poison(self) -> None:
        from networking.forwarder import MitmForwarder
        from networking.killer import Killer

        killer = Killer.__new__(Killer)
        killer.forwarders = {}
        killer.killed = {}
        killer._udp_trickle_by_mac = {}
        fw = MitmForwarder()
        fw.running = True
        fw._trickle_thread_disabled = True
        killer.forwarders['aa'] = fw
        calls: list[str] = []

        def _kill(victim, *args, **kwargs):
            del args, kwargs
            calls.append('kill')
            killer.killed[victim['mac']] = victim

        killer.kill = _kill
        killer.apply_percent_cut = lambda *args, **kwargs: calls.append('cut') or True
        ok = killer.apply_udp_trickle(
            {'mac': 'aa', 'ip': '10.0.0.8'},
            port=3074,
            inbound=True,
            outbound=True,
            packets=20,
            interval_ms=1000,
        )
        self.assertTrue(ok)
        self.assertEqual(calls, ['kill', 'cut'])
        self.assertTrue(fw.udp_trickle_enabled)
        self.assertEqual(fw.udp_trickle_port, 3074)
        self.assertEqual(fw.udp_trickle_queued(), 0)

    def test_replaced_forwarder_keeps_the_trickle(self) -> None:
        from networking.forwarder import MitmForwarder
        from networking.killer import Killer

        killer = Killer.__new__(Killer)
        killer.forwarders = {}
        killer._udp_trickle_by_mac = {
            'aa': {
                'port': 3074,
                'inbound': True,
                'outbound': True,
                'packets': 1,
                'interval_ms': 100,
            }
        }
        fw = MitmForwarder()
        fw.running = True
        fw._trickle_thread_disabled = True
        killer.forwarders['aa'] = fw
        killer._reattach_udp_trickle('aa')
        self.assertTrue(fw.udp_trickle_enabled)
        self.assertEqual(fw.udp_trickle_port, 3074)


class TestUdpTrickleUi(unittest.TestCase):
    def test_left_panel_has_one_trickle_and_no_cap(self) -> None:
        with open(os.path.join(_SRC, 'gui', 'main.py'), encoding='utf-8') as handle:
            main = handle.read()
        with open(
            os.path.join(_SRC, 'gui', 'impairment_trickle.py'), encoding='utf-8'
        ) as handle:
            trickle = handle.read()
        self.assertIn("QGroupBox('UDP Trickle'", main)
        self.assertIn("setObjectName('groupInlineReserve')", main)
        self.assertIn('addWidget(self.groupInlineReserve, 7, 1, 1, 4)', main)
        self.assertIn("QPushButton('UDP Trickle: OFF', self.groupInlineReserve)", main)
        self.assertIn("setObjectName('spinUdpTricklePort')", main)
        self.assertIn("setObjectName('spinUdpTricklePackets')", main)
        self.assertIn("setObjectName('spinUdpTrickleInterval')", main)
        self.assertIn('self.spinUdpTricklePackets.setValue(20)', main)
        self.assertIn('self.spinUdpTrickleInterval.setValue(1000)', main)
        self.assertIn('self.spinUdpTricklePort.setSingleStep(100)', main)
        self.assertIn('self.spinUdpTrickleInterval.setSingleStep(100)', main)
        self.assertNotIn('chkUdpTrickle', main)
        self.assertNotIn('lblUdpTrickleQueued', main)
        self.assertIn('def _sync_lower_flow_chrome', main)
        self.assertIn('def _center_flow_button', main)
        self.assertIn("'inbound': True", trickle)
        self.assertIn("'outbound': True", trickle)
        self.assertIn('· {queued}', trickle)
        self.assertNotIn('Add queue', main)
        self.assertNotIn('queue_cap', main)
        self.assertIn('use_arp_mitm', trickle)
        self.assertIn('use_windivert', trickle)
        self.assertNotIn('_ics_lag_gate', trickle)
        self.assertIn('not the hotspot', trickle)
        self.assertIn('apply_udp_trickle', trickle)
        self.assertIn('def _shortcut_global_trickle', trickle)
        self.assertIn("QShortcut(QKeySequence(Qt.Key_T)", main)
        self.assertIn("'key_trickle'", main)
        restore = main[main.index('def _restore_chrome_button_surface'):main.index('def closeEvent')]
        self.assertIn('self._updateUdpTrickleButtonState()', restore)
        self.assertLess(
            restore.index('btn is self.btnUdpTrickle'),
            restore.index('btn.setStyleSheet(self.BUTTON_NORMAL_STYLE)'),
        )
        self.assertIn('self.killer.unkill(victim)', trickle)
        self.assertIn('heal_local_gateway_neighbor_async', trickle)
        with open(os.path.join(_SRC, 'networking', 'killer.py'), encoding='utf-8') as handle:
            killer_py = handle.read()
        arm = killer_py[killer_py.index('def apply_udp_trickle') : killer_py.index('def update_udp_trickle')]
        self.assertIn('aggressive=True', arm)
        mitm = os.path.join(_SRC, 'gui', 'impairment_mitm.py')
        with open(mitm, encoding='utf-8') as handle:
            reconcile = handle.read()
        reconcile = reconcile[reconcile.index('def _reconcile_idle_mitm_state'):]
        self.assertIn('udp_trickle_active', reconcile)
        stop = trickle[trickle.index('def stopUdpTrickle'):]
        self.assertLess(stop.index('clear_udp_trickle'), stop.index('self.killer.unkill(victim)'))
        start = main.index('def ScanThread_Starter')
        store_at = main.index('self.killer.store()', start)
        self.assertIn('stopUdpTrickle', main[start:store_at])


class TestLocalGatewayHeal(unittest.TestCase):
    def _killer(self):
        from networking.killer import Killer

        killer = Killer.__new__(Killer)
        killer.iface = type('I', (), {})()
        killer.iface.ip = '192.168.1.56'
        killer.iface.mac = 'AA:BB:CC:DD:EE:FF'
        killer.iface.name = 'Wi-Fi'
        killer.router = {'ip': '192.168.1.1', 'mac': '74:24:9F:3A:A3:75'}
        killer._restore_router = {}
        return killer

    def test_poisoned_gateway_arp_is_deleted_and_relearned(self) -> None:
        from unittest import mock
        from networking import killer as killer_mod

        killer = self._killer()
        seen = {'n': 0}

        def lookup(ip, iface_ip):
            del ip, iface_ip
            seen['n'] += 1
            if seen['n'] == 1:
                return 'AA:BB:CC:DD:EE:FF'
            return '74:24:9F:3A:A3:75'

        with mock.patch.object(killer_mod, 'lookup_mac_from_arp_table', side_effect=lookup), \
                mock.patch.object(killer_mod, 'run_command') as run, \
                mock.patch.object(killer, '_pin_local_gateway_neighbor_async') as pin:
            self.assertTrue(killer.heal_local_gateway_neighbor())
        cmds = [tuple(call.args[0]) for call in run.call_args_list]
        self.assertIn(('arp', '-d', '192.168.1.1'), cmds)
        self.assertTrue(any(cmd[:2] == ('ping', '-n') for cmd in cmds))
        self.assertEqual(killer.router['mac'], '74:24:9F:3A:A3:75')
        pin.assert_called_once()

    def test_real_gateway_arp_is_left_alone(self) -> None:
        from unittest import mock
        from networking import killer as killer_mod

        killer = self._killer()
        with mock.patch.object(
            killer_mod, 'lookup_mac_from_arp_table', return_value='74:24:9F:3A:A3:75'
        ), mock.patch.object(killer_mod, 'run_command') as run:
            self.assertFalse(killer.heal_local_gateway_neighbor())
        run.assert_not_called()

    def test_pin_refuses_a_mac_windows_did_not_learn(self) -> None:
        from unittest import mock
        from networking import killer as killer_mod

        killer = self._killer()
        killer.router = {'ip': '192.168.1.1', 'mac': '11:22:33:44:55:66'}
        killer._restore_router = {}
        with mock.patch.object(killer_mod, 'run_command') as run:
            killer._pin_local_gateway_neighbor_async()
        run.assert_not_called()


if __name__ == '__main__':
    unittest.main()
