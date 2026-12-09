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


class TestUdpTrickleKiller(unittest.TestCase):
    def test_live_forwarder_is_configured_without_restart(self) -> None:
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


if __name__ == '__main__':
    unittest.main()
