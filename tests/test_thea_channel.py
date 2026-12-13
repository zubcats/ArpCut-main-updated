"""Thea's update channel stays off main and experimental."""

import json
import os
import sys
import unittest
from importlib.machinery import SourceFileLoader
from unittest.mock import patch

_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), '..'))
if _ROOT not in sys.path:
    sys.path.insert(0, os.path.join(_ROOT, 'src'))

from constants import SETTINGS_KEYS, SETTINGS_VALS
from networking.livebox_access import LIVEBOX_USERNAME, LiveboxClient, LiveboxError, canonical_mac
from tools.updater_core import (
    _installer_asset_name,
    _normalized_update_channel,
    _release_tag_for_channel,
    is_thea_build,
    selected_update_url,
)

_CI = SourceFileLoader(
    'ci_apply_build_constants',
    os.path.join(_ROOT, 'tools', 'ci_apply_build_constants.py'),
).load_module()


class _Resp:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode('utf-8')

    def read(self):
        return self._raw

    def close(self):
        return None


class TheaChannelTest(unittest.TestCase):
    def test_settings_keys_match_values(self):
        self.assertEqual(len(SETTINGS_KEYS), len(SETTINGS_VALS))
        self.assertEqual(SETTINGS_KEYS[-1], 'livebox_admin_password')
        self.assertEqual(SETTINGS_VALS[-1], '')

    def test_thea_ref_is_its_own_channel(self):
        self.assertEqual(_CI.resolve_update_channel('thea', 'branch', ''), 'thea')
        self.assertEqual(_CI.resolve_update_channel('experimental', 'branch', ''), 'experimental')
        self.assertEqual(_CI.resolve_update_channel('main', 'branch', ''), 'main')
        self.assertEqual(_CI.resolve_update_channel('thea', 'branch', 'experimental'), 'experimental')
        self.assertEqual(_CI.resolve_update_channel('feature', 'branch', ''), 'experimental')

    def test_thea_update_url_is_not_experimental(self):
        import tools.updater_core as uc

        with patch.object(uc, 'UPDATE_CHANNEL', 'thea'), patch.object(
            uc, 'UPDATE_DOWNLOAD_URL_THEA', 'https://example.test/ZubCut-Setup-thea.exe'
        ):
            self.assertTrue(is_thea_build())
            self.assertEqual(
                selected_update_url(),
                'https://example.test/ZubCut-Setup-thea.exe',
            )
            self.assertEqual(_release_tag_for_channel(_normalized_update_channel()), 'thea-latest')
            self.assertEqual(_installer_asset_name(_normalized_update_channel()), 'ZubCut-Setup-thea.exe')

    def test_unknown_channel_stays_experimental(self):
        import tools.updater_core as uc

        with patch.object(uc, 'UPDATE_CHANNEL', 'beta'), patch.object(
            uc, 'UPDATE_DOWNLOAD_URL_EXPERIMENTAL', 'https://example.test/experimental.exe'
        ), patch.object(
            uc, 'UPDATE_DOWNLOAD_URL_THEA', 'https://example.test/thea.exe'
        ):
            self.assertFalse(is_thea_build())
            self.assertEqual(_normalized_update_channel(), 'experimental')
            self.assertEqual(selected_update_url(), 'https://example.test/experimental.exe')

    def test_workflow_publishes_thea_separately(self):
        with open(
            os.path.join(_ROOT, '.github', 'workflows', 'build-windows-installer.yml'),
            encoding='utf-8',
        ) as handle:
            text = handle.read()
        self.assertIn('- thea', text)
        self.assertIn('thea-latest', text)
        self.assertIn('ZubCut-Setup-thea.exe', text)
        self.assertIn("github.ref_name != 'thea'", text)
        self.assertNotIn('WinDivert', text)
        self.assertNotIn('build_clumzy_engine', text)


class LiveboxAccessTest(unittest.TestCase):
    def test_mac_canonical(self):
        self.assertEqual(canonical_mac('aa-bb-cc-dd-ee-ff'), 'AA:BB:CC:DD:EE:FF')
        self.assertEqual(canonical_mac('not-a-mac'), '')

    def test_block_sends_admin_login_and_disable_override(self):
        calls = []

        def opener(req, timeout=0):
            del timeout
            body = json.loads(req.data.decode('utf-8'))
            calls.append(body)
            if body['method'] == 'createContext':
                return _Resp({'status': 0, 'data': {'contextID': 'ctx-1'}})
            if body['method'] == 'getSchedule':
                return _Resp({
                    'status': 0,
                    'data': {
                        'scheduleInfo': {
                            'ID': 'AA:BB:CC:DD:EE:FF',
                            'base': 'Weekly',
                            'def': 'Enable',
                            'schedule': [{'start': '00:00'}],
                        }
                    },
                })
            if body['method'] == 'addSchedule':
                return _Resp({'status': 0, 'data': {}})
            raise AssertionError(body['method'])

        client = LiveboxClient('192.168.1.1', 'secret', opener=opener)
        client.set_internet('aa:bb:cc:dd:ee:ff', True)
        client.set_internet('aa:bb:cc:dd:ee:ff', False)
        self.assertEqual(calls[0]['parameters']['username'], LIVEBOX_USERNAME)
        self.assertEqual(calls[0]['parameters']['password'], 'secret')
        self.assertEqual(calls[2]['parameters']['info']['override'], 'Disable')
        self.assertEqual(calls[2]['parameters']['info']['schedule'], [{'start': '00:00'}])
        self.assertEqual(calls[4]['parameters']['info']['override'], 'Enable')
        self.assertNotIn('secret', json.dumps(calls[2]))

    def test_login_failure_does_not_echo_the_password(self):
        def opener(req, timeout=0):
            del req, timeout
            return _Resp({'status': 1, 'errors': [{'description': 'Authentication error secret'}]})

        client = LiveboxClient('192.168.1.1', 'secret', opener=opener)
        with self.assertRaises(LiveboxError) as caught:
            client.set_internet('aa:bb:cc:dd:ee:ff', True)
        self.assertNotIn('secret', str(caught.exception))

    def test_empty_password_does_not_call_the_box(self):
        def opener(req, timeout=0):
            del req, timeout
            raise AssertionError('network')

        client = LiveboxClient('192.168.1.1', '   ', opener=opener)
        with self.assertRaises(LiveboxError):
            client.set_internet('aa:bb:cc:dd:ee:ff', True)


class TheaDispatchTest(unittest.TestCase):
    def test_thea_kill_does_not_enter_the_arp_path(self):
        from gui.impairment_kill import ImpairmentKillMixin

        class Dummy:
            def _thea_toggle_kill(self):
                self.called = True

            def connected(self):
                raise AssertionError('arp path')

        dummy = Dummy()
        with patch('tools.updater_core.is_thea_build', return_value=True):
            ImpairmentKillMixin.toggleKill(dummy, 'test')
        self.assertTrue(dummy.called)

    def test_other_builds_do_not_use_the_livebox_kill_path(self):
        from gui.impairment_kill import ImpairmentKillMixin

        class Dummy:
            def __init__(self):
                self.called = False
                self.hit = False

            def _thea_toggle_kill(self):
                self.called = True

            def connected(self):
                self.hit = True
                return False

        dummy = Dummy()
        with patch('tools.updater_core.is_thea_build', return_value=False):
            ImpairmentKillMixin.toggleKill(dummy, 'test')
        self.assertFalse(dummy.called)
        self.assertTrue(dummy.hit)

    def test_thea_lag_and_dupe_call_livebox_timers(self):
        from gui.impairment_dupe import ImpairmentDupeMixin
        from gui.impairment_lag import ImpairmentLagMixin

        class Dummy:
            def __init__(self):
                self.started = None

            def _thea_start_lag(self, device):
                self.started = ('lag', device)

            def _thea_start_dupe(self, device, duration_ms):
                self.started = ('dupe', device, duration_ms)

            def _resolve_flow_start_device(self, device):
                raise AssertionError(device)

        device = {'mac': 'aa:bb:cc:dd:ee:ff', 'ip': '192.168.1.20'}
        dummy = Dummy()
        with patch('tools.updater_core.is_thea_build', return_value=True):
            ImpairmentLagMixin.startLagSwitch(dummy, device)
            self.assertEqual(dummy.started[0], 'lag')
            ImpairmentDupeMixin.startDupe(dummy, device, 1500, 'both')
            self.assertEqual(dummy.started, ('dupe', device, 1500))


if __name__ == '__main__':
    unittest.main()
