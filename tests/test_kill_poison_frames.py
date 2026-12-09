"""LAN Kill poison/restore frames: unicast poison, honest restore, request + reply."""
from __future__ import annotations

import os
import sys
import threading
import unittest
from unittest import mock

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_SRC = os.path.join(_ROOT, 'src')
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from networking.ifaces import NetFace
from networking.killer import Killer


def _face(name: str, guid: str, ip: str, mac: str) -> NetFace:
    return NetFace(
        {
            'name': name,
            'guid': guid,
            'mac': mac,
            'ips': [ip],
        }
    )


class TestKillPoisonFrames(unittest.TestCase):
    def _poison_block(self) -> str:
        path = os.path.join(_SRC, 'networking', 'killer.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        return src[src.index('def _poison_frames'): src.index('def _poison_arp_now')]

    def test_poison_frames_keep_unicast_and_victim_broadcast(self) -> None:
        block = self._poison_block()
        self.assertIn("dst=victim['mac']", block)
        self.assertIn("dst=self.router['mac']", block)
        self.assertNotIn('iface_is_wireless', block)
        self.assertNotIn('if wifi', block)
        self.assertIn('ff:ff:ff:ff:ff:ff', block)
        self.assertIn("pdst=victim['ip']", block)
        self.assertIn('_poison_hwsrc', block)
        self.assertIn('src=src', block)
        self.assertIn('hwsrc=src', block)

    def test_poison_send_aborts_mid_burst_after_unkill(self) -> None:
        path = os.path.join(_SRC, 'networking', 'killer.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        now = src[src.index('def _poison_arp_now('): src.index('def _poison_arp_now_async')]
        worker = src[src.index('def _kill_arp_worker'): src.index('def unkill(')]
        self.assertIn('victim[\'mac\'] not in self.killed', now)
        self.assertIn('for frame in frames:', now)
        self.assertLess(now.index('for frame in frames:'), now.rindex('not in self.killed'))
        self.assertIn('for frame in frames:', worker)
        self.assertIn('self._op_seq.get(mac) != seq', worker)
        self.assertGreater(worker.index('frames = self._poison_frames(victim)'), worker.index('while ('))

    def test_poison_frames_include_request_and_reply(self) -> None:
        block = self._poison_block()
        self.assertIn('op=1', block)
        self.assertIn('op=2', block)
        # Both ends of the MITM pair get request + reply; router-side is reinforced.
        self.assertGreaterEqual(block.count('op=1'), 2)
        self.assertGreaterEqual(block.count('op=2'), 2)
        self.assertIn('to_router_req', block)
        self.assertGreaterEqual(block.count('to_router_req'), 2)


class TestKillRestoreFrames(unittest.TestCase):
    def _restore_block(self) -> str:
        path = os.path.join(_SRC, 'networking', 'killer.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        return src[src.index('def _restore_frames'): src.index('def _restore_arp_now')]

    def _unkill_block(self) -> str:
        path = os.path.join(_SRC, 'networking', 'killer.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        return src[src.index('def unkill'): src.index('def reinforce_restore')]

    def _killer(self, *, wifi: bool) -> Killer:
        k = Killer.__new__(Killer)
        name = 'Wi-Fi' if wifi else 'Ethernet'
        k.iface = _face(
            name,
            r'\Device\NPF_{5B106E08-62B0-4A70-B2AC-AEDD80B5B255}',
            '192.168.1.56',
            'aa:aa:aa:aa:aa:aa',
        )
        k.router = {'ip': '192.168.1.1', 'mac': '74:24:9f:3a:a3:75'}
        k.killed = {}
        k._op_seq = {}
        k._socket = None
        k._socket_lock = threading.RLock()
        # 0 = unknown. A CI machine whose adapter is really named Ethernet
        # must not take the Livebox path unless a test sets IfType 6.
        k._iftype = 0
        return k

    def test_restore_frames_use_honest_hwsrc_not_pc_mac(self) -> None:
        block = self._restore_block()
        self.assertIn('hwsrc=router_mac', block)
        self.assertIn('hwsrc=victim_mac', block)
        self.assertIn('op=1', block)
        self.assertIn('op=2', block)
        self.assertIn('ff:ff:ff:ff:ff:ff', block)
        self.assertNotIn('if wifi', block)
        self.assertNotIn('_refresh_router_mac_for_mitm', self._unkill_block())
        lan = self._unkill_block()
        self.assertIn('_ensure_restore_pass', lan)
        self.assertIn('_pin_local_gateway_neighbor_async', lan)
        self.assertIn('_unkill_restore_worker', lan)
        self.assertNotIn('self._restore_arp_now(', lan)
        self.assertLess(lan.index('self._next_op_seq'), lan.index('_ensure_restore_pass'))
        ics = lan[lan.index('if ics_mode:'): lan.index('else:')]
        self.assertIn('self._stop_forwarder(mac)', ics)

    def test_wifi_restore_broadcasts_honest_gateway_like_poison(self) -> None:
        from scapy.all import ARP, Ether

        k = self._killer(wifi=True)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._restore_frames(victim)
        self.assertTrue(frames)
        bcast = [f for f in frames if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff']
        gateway = [
            f
            for f in bcast
            if str(f[ARP].psrc) == '192.168.1.1'
            and str(f[ARP].hwdst).lower() == '00:e4:21:44:ed:0c'
        ]
        self.assertEqual(len(gateway), 4)
        as_router = [
            f for f in gateway if str(f[Ether].src).lower() == '74:24:9f:3a:a3:75'
        ]
        self.assertEqual(len(as_router), 2)
        for f in gateway:
            self.assertEqual(str(f[ARP].hwsrc).lower(), '74:24:9f:3a:a3:75')
            self.assertEqual(str(f[ARP].pdst), '192.168.1.248')
            self.assertEqual(str(f[ARP].hwdst).lower(), '00:e4:21:44:ed:0c')
            self.assertNotEqual(str(f[ARP].hwsrc).lower(), 'aa:aa:aa:aa:aa:aa')
        # A broadcast who-has may name the PS5 only as the sender MAC.
        # hwsrc = this PC would re-poison the router.
        victim_from_pc = [
            f
            for f in frames
            if str(f[ARP].psrc) == '192.168.1.248'
            and str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff'
            and str(f[ARP].hwsrc).lower() == 'aa:aa:aa:aa:aa:aa'
        ]
        self.assertEqual(victim_from_pc, [])

    def test_restore_asks_router_to_answer_ps5(self) -> None:
        from scapy.all import ARP, Ether

        k = self._killer(wifi=True)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._restore_frames(victim)
        solicit = [
            f
            for f in frames
            if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff'
            and int(f[ARP].op) == 1
            and str(f[ARP].psrc) == '192.168.1.248'
            and str(f[ARP].hwsrc).lower() == 'ff:ff:ff:ff:ff:ff'
            and str(f[ARP].pdst) == '192.168.1.1'
            and str(f[ARP].hwdst).lower() in ('00:00:00:00:00:00', '0:0:0:0:0:0')
        ]
        self.assertGreaterEqual(len(solicit), 1)
        self.assertEqual(str(solicit[0][Ether].src).lower(), 'aa:aa:aa:aa:aa:aa')
        discover = [
            f
            for f in frames
            if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff'
            and int(f[ARP].op) == 1
            and str(f[ARP].psrc) == '192.168.1.56'
            and str(f[ARP].hwsrc).lower() == 'aa:aa:aa:aa:aa:aa'
            and str(f[ARP].pdst) == '192.168.1.248'
        ]
        self.assertGreaterEqual(len(discover), 1)

    def test_restore_asks_ps5_to_answer_the_router_before_the_gateway_who_has(self) -> None:
        from scapy.all import ARP, Ether

        k = self._killer(wifi=True)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._restore_frames(victim)
        find_at = None
        solicit_at = None
        for i, f in enumerate(frames):
            if str(f[Ether].dst).lower() != 'ff:ff:ff:ff:ff:ff' or int(f[ARP].op) != 1:
                continue
            if (
                find_at is None
                and str(f[ARP].psrc) == '192.168.1.1'
                and str(f[ARP].hwsrc).lower() == '74:24:9f:3a:a3:75'
                and str(f[ARP].pdst) == '192.168.1.248'
            ):
                find_at = i
            if (
                solicit_at is None
                and str(f[ARP].psrc) == '192.168.1.248'
                and str(f[ARP].hwsrc).lower() == 'ff:ff:ff:ff:ff:ff'
                and str(f[ARP].pdst) == '192.168.1.1'
            ):
                solicit_at = i
        self.assertIsNotNone(find_at)
        self.assertIsNotNone(solicit_at)
        self.assertLess(find_at, solicit_at)

    def test_restore_uses_kill_on_gateway_when_cache_points_at_pc(self) -> None:
        from scapy.all import ARP

        k = self._killer(wifi=True)
        k._restore_router = {'ip': '192.168.1.1', 'mac': '74:24:9F:3A:A3:75'}
        k.router = {'ip': '192.168.1.1', 'mac': 'AA:AA:AA:AA:AA:AA'}
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._restore_frames(victim)
        self.assertTrue(frames)
        for f in frames:
            if str(f[ARP].psrc) == '192.168.1.1':
                self.assertEqual(str(f[ARP].hwsrc).lower(), '74:24:9f:3a:a3:75')

    def test_ethernet_named_bind_still_broadcasts_restore(self) -> None:
        """Router-wired PS5 only hears isolation broadcast; bind name must not drop it."""
        from scapy.all import ARP, Ether

        k = self._killer(wifi=False)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._restore_frames(victim)
        bcast = [f for f in frames if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff']
        gateway = [
            f
            for f in bcast
            if str(f[ARP].psrc) == '192.168.1.1'
            and str(f[ARP].hwdst).lower() == '00:e4:21:44:ed:0c'
        ]
        self.assertEqual(len(gateway), 4)
        for f in gateway:
            self.assertEqual(str(f[ARP].hwsrc).lower(), '74:24:9f:3a:a3:75')
            self.assertEqual(str(f[ARP].pdst), '192.168.1.248')

    def test_restore_now_sends_all_restore_frames(self) -> None:
        k = self._killer(wifi=True)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        k._op_seq[victim['mac']] = 1
        sent = []

        class _Sock:
            closed = False

            def send(self, frame):
                sent.append(frame)

        k._socket = _Sock()
        k._restore_arp_now(victim, seq=1, repeats=1, delay_s=0)
        self.assertEqual(len(sent), len(k._restore_frames(victim)))

    def test_restore_now_worker_opens_cold_socket(self) -> None:
        k = self._killer(wifi=True)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        k._op_seq[victim['mac']] = 1
        sent = []

        class _Sock:
            closed = False

            def send(self, frame):
                sent.append(frame)

        k._socket = None
        k.l2_socket_ready = lambda: bool(k._socket)  # type: ignore[method-assign]

        def _open():
            k._socket = _Sock()
            return k._socket

        k._get_socket = _open  # type: ignore[method-assign]
        k._restore_arp_now(
            victim, seq=1, repeats=1, delay_s=0, allow_async=False
        )
        self.assertEqual(len(sent), len(k._restore_frames(victim)))

    def _assert_victim_targeted_poison_broadcast(self, *, wifi: bool) -> None:
        from scapy.all import ARP, Ether

        k = self._killer(wifi=wifi)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._poison_frames(victim)
        bcast = [f for f in frames if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff']
        self.assertEqual(len(bcast), 2)
        for f in bcast:
            self.assertEqual(str(f[ARP].pdst), '192.168.1.248')
            self.assertEqual(str(f[ARP].hwdst).lower(), '00:e4:21:44:ed:0c')
            self.assertEqual(str(f[ARP].psrc), '192.168.1.1')
            self.assertEqual(str(f[ARP].hwsrc).lower(), 'aa:aa:aa:aa:aa:aa')
            self.assertNotEqual(str(f[ARP].psrc), '192.168.1.248')

    def test_wifi_poison_broadcasts_are_victim_targeted(self) -> None:
        self._assert_victim_targeted_poison_broadcast(wifi=True)

    def test_ethernet_poison_broadcasts_are_victim_targeted(self) -> None:
        self._assert_victim_targeted_poison_broadcast(wifi=False)

    def test_iftype6_drops_gateway_broadcast_and_keeps_unicast(self) -> None:
        from scapy.all import ARP, Ether

        k = self._killer(wifi=False)
        k._iftype = 6
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._poison_frames(victim)
        self.assertTrue(frames)
        self.assertFalse(
            any(str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff' for f in frames)
        )
        to_ps5 = [f for f in frames if str(f[Ether].dst).lower() == '00:e4:21:44:ed:0c']
        to_router = [f for f in frames if str(f[Ether].dst).lower() == '74:24:9f:3a:a3:75']
        self.assertGreaterEqual(len(to_ps5), 2)
        self.assertGreaterEqual(len(to_router), 2)
        for f in to_ps5:
            self.assertEqual(str(f[ARP].psrc), '192.168.1.1')
            self.assertEqual(str(f[ARP].hwsrc).lower(), 'aa:aa:aa:aa:aa:aa')
        for f in to_router:
            self.assertEqual(str(f[ARP].psrc), '192.168.1.248')
            self.assertEqual(str(f[ARP].hwsrc).lower(), 'aa:aa:aa:aa:aa:aa')

    def test_iftype71_named_ethernet_still_broadcasts(self) -> None:
        from scapy.all import Ether

        k = self._killer(wifi=False)
        k._iftype = 71
        self.assertFalse(k._wired_lan_pc())
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = k._poison_frames(victim)
        self.assertEqual(
            sum(1 for f in frames if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff'),
            2,
        )

    def test_wifi_and_vethernet_keep_broadcasts_when_iftype_is_6(self) -> None:
        from scapy.all import Ether

        wifi = self._killer(wifi=True)
        wifi._iftype = 6
        self.assertFalse(wifi._wired_lan_pc())
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        frames = wifi._poison_frames(victim)
        self.assertEqual(
            sum(1 for f in frames if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff'),
            2,
        )
        virtual = self._killer(wifi=False)
        virtual.iface = _face(
            'vEthernet (Default Switch)',
            r'\Device\NPF_{VETHERNET}',
            '172.26.224.1',
            'aa:aa:aa:aa:aa:aa',
        )
        virtual._iftype = 6
        self.assertFalse(virtual._wired_lan_pc())
        frames = virtual._poison_frames(victim)
        self.assertEqual(
            sum(1 for f in frames if str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff'),
            2,
        )

    def test_wired_followup_waits_and_ignores_our_own_mac(self) -> None:
        from scapy.all import ARP

        k = self._killer(wifi=False)
        k._iftype = 6
        our = 'aa:aa:aa:aa:aa:aa'
        victim_ip = '192.168.1.248'
        router_ip = '192.168.1.1'
        self.assertTrue(
            k._wired_arp_needs_followup(
                ARP(op=1, psrc=victim_ip, hwsrc='00:e4:21:44:ed:0c', pdst=router_ip),
                victim_ip,
                router_ip,
                our,
            )
        )
        self.assertTrue(
            k._wired_arp_needs_followup(
                ARP(op=1, psrc=router_ip, hwsrc='74:24:9f:3a:a3:75', pdst=victim_ip),
                victim_ip,
                router_ip,
                our,
            )
        )
        self.assertTrue(
            k._wired_arp_needs_followup(
                ARP(op=2, psrc=router_ip, hwsrc='74:24:9f:3a:a3:75', pdst=victim_ip),
                victim_ip,
                router_ip,
                our,
            )
        )
        self.assertFalse(
            k._wired_arp_needs_followup(
                ARP(op=1, psrc=victim_ip, hwsrc=our, pdst=router_ip),
                victim_ip,
                router_ip,
                our,
            )
        )
        victim = {'ip': victim_ip, 'mac': '00:e4:21:44:ed:0c'}
        k.killed = {victim['mac']: victim}
        k._op_seq = {victim['mac']: 3}
        sent = []
        k._send_packet = sent.append  # type: ignore[method-assign]
        with mock.patch('networking.killer.threading.Timer') as timer, mock.patch(
            'networking.killer.monotonic', side_effect=[10.0, 10.01]
        ):
            k._schedule_wired_followup(victim, victim['mac'], 3)
            k._schedule_wired_followup(victim, victim['mac'], 3)
            self.assertEqual(
                [call.args[0] for call in timer.call_args_list],
                [0.03, 0.08, 0.16],
            )
        self.assertEqual(sent, [])
        k._send_wired_followup(victim, victim['mac'], 3)
        self.assertTrue(sent)
        from scapy.all import Ether

        self.assertFalse(
            any(str(f[Ether].dst).lower() == 'ff:ff:ff:ff:ff:ff' for f in sent)
        )

    def test_wifi_steady_poison_stays_at_least_one_second(self) -> None:
        path = os.path.join(_SRC, 'networking', 'killer.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        worker = src[src.index('def _kill_arp_worker'): src.index('def unkill(')]
        wired_at = worker.index('if self._wired_lan_pc():')
        self.assertIn('total_wait = 0.2', worker[wired_at:wired_at + 120])
        self.assertIn('total_wait = max(1.0, float(wait_after))', worker)
        kill = src[src.index('def kill('): src.index('def _apply_traffic_cut_sync')]
        contest = src[src.index('def _contest_router_arp'): src.index('def _poison_frames')]
        self.assertIn('if not ics_mode and self._wired_lan_pc():', kill)
        on = contest[contest.index('def _on'):]
        self.assertNotIn('_send_packet', on)
        self.assertLess(contest.index('router_ip = '), contest.index('def _on'))

    def test_lan_unkill_flips_to_pass_through(self) -> None:
        k = self._killer(wifi=True)
        k._unkill_relays = set()
        k._restore_pass_until = {}
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        k.killed = {victim['mac']: victim}
        k._op_seq = {victim['mac']: 0}
        k.forwarders = {victim['mac']: mock.Mock(running=True)}
        k.l2_socket_ready = lambda: False  # type: ignore[method-assign]
        k.prewarm_l2_socket = lambda join_ms=0: False  # type: ignore[method-assign]
        k._unkill_restore_worker = lambda *a, **kw: None  # type: ignore[method-assign]
        k._sync_iface_for_victim = lambda *a, **kw: None  # type: ignore[method-assign]
        k._refresh_router_mac_for_mitm = lambda: None  # type: ignore[method-assign]
        k._unblock_victim_firewall = mock.Mock()  # type: ignore[method-assign]
        k._stop_forwarder = mock.Mock()  # type: ignore[method-assign]
        k.resume_percent_cut_live = mock.Mock(return_value=True)  # type: ignore[method-assign]
        k._hold_restore_pass = mock.Mock()  # type: ignore[method-assign]
        k._pin_local_gateway_neighbor_async = mock.Mock()  # type: ignore[method-assign]
        with mock.patch('networking.killer.enable_ip_forwarding') as enable:
            k.unkill(victim, ics_mode=False)
        k._unblock_victim_firewall.assert_called_once()
        k._stop_forwarder.assert_not_called()
        k.resume_percent_cut_live.assert_called_once_with(victim['mac'])
        k._hold_restore_pass.assert_called_once()
        k._pin_local_gateway_neighbor_async.assert_called_once()
        enable.assert_not_called()
        self.assertNotIn(victim['mac'], k._unkill_relays)
        self.assertNotIn(victim['mac'], k.killed)

    def test_seal_hard_drop_skips_when_not_killed(self) -> None:
        k = self._killer(wifi=True)
        mac = '00:e4:21:44:ed:0c'
        fw = mock.Mock(running=True, drop_from_victim=False, drop_to_victim=False)
        k.forwarders = {mac: fw}
        k.killed = {}
        self.assertFalse(k._seal_hard_drop(mac))
        self.assertFalse(fw.drop_from_victim)

    def test_apply_percent_cut_after_off_does_not_rearm(self) -> None:
        k = self._killer(wifi=True)
        victim = {'ip': '192.168.1.248', 'mac': '00:e4:21:44:ed:0c'}
        k.killed = {}
        k.kill = mock.Mock()  # type: ignore[method-assign]
        self.assertFalse(k.apply_percent_cut(victim, pass_percent=0, arm_if_needed=False))
        k.kill.assert_not_called()

    def test_seal_hard_drop_reverts_after_unkill(self) -> None:
        k = self._killer(wifi=True)
        mac = '00:e4:21:44:ed:0c'
        fw = mock.Mock(running=True, drop_from_victim=False, drop_to_victim=False)
        fw.pass_all_live = mock.Mock()
        k.forwarders = {mac: fw}

        class _RaceDict(dict):
            def __contains__(self, key, _n=[0]):
                _n[0] += 1
                if _n[0] == 1:
                    return True
                return False

        k.killed = _RaceDict({mac: {'mac': mac}})
        self.assertFalse(k._seal_hard_drop(mac))
        fw.pass_all_live.assert_called()

    def test_idle_reconcile_keeps_pass_through_forwarders(self) -> None:
        path = os.path.join(_SRC, 'gui', 'impairment_mitm.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        start = src.index('def _reconcile_idle_mitm_state')
        block = src[start : start + 4000]
        self.assertIn('disable_percent_cut', block)
        self.assertIn('if pass_all:', block)
        self.assertNotIn('_restore_pass_until', block)
        self.assertNotIn('_unkill_relays', block)

    def test_lan_off_keeps_restore_broadcast(self) -> None:
        path = os.path.join(_SRC, 'networking', 'killer.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        reinforce = src[src.index('def reinforce_restore') : src.index('def _restore_frames')]
        self.assertNotIn('unicast_only', reinforce)
        worker = src[src.index('def _unkill_restore_worker') : src.index('def kill_all')]
        self.assertNotIn('unicast_only', worker)
        self.assertIn('(120.0, 2)', worker)

    def test_unkill_all_uses_per_device_unkill_for_lan(self) -> None:
        path = os.path.join(_SRC, 'networking', 'killer.py')
        with open(path, encoding='utf-8') as f:
            src = f.read()
        block = src[src.index('def unkill_all'): src.index('def store')]
        self.assertIn('self.unkill(victim, ics_mode=False)', block)


if __name__ == '__main__':
    unittest.main()
