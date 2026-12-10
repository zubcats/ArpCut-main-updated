"""Standalone Clumzy engine stays in the repo and stays off the ZubCut window."""
from __future__ import annotations

import os
import unittest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_SRC = os.path.join(_ROOT, 'src')


def _read(rel: str) -> str:
    with open(os.path.join(_ROOT, rel), encoding='utf-8') as fh:
        return fh.read()


class ClumzyEngineSourceTests(unittest.TestCase):
    def test_engine_network_type_is_extern(self) -> None:
        hdr = _read('native/clumzy_engine/src/common.h')
        self.assertIn('extern int NetworkType;', hdr)
        api = _read('native/clumzy_engine/src/clumzy_api.c')
        self.assertIn('int NetworkType', api)

    def test_iup_stub_defines_default(self) -> None:
        stub = _read('native/clumzy_engine/include/iup.h')
        self.assertIn('#define IUP_DEFAULT 0', stub)

    def test_freeze_profile(self) -> None:
        import sys

        sys.path.insert(0, _SRC)
        from tools.clumzy_mode_profile import (
            CYCLE_SETTLE_S,
            DROP_CHANCE_PCT,
            FILTER,
            LAG_MS,
            NETWORK_REMOTE,
        )

        self.assertEqual(FILTER, 'true')
        self.assertEqual(NETWORK_REMOTE, 2)
        self.assertEqual(LAG_MS, 100)
        self.assertEqual(DROP_CHANCE_PCT, 100.0)
        self.assertEqual(CYCLE_SETTLE_S, 0.08)

    def test_hotspot_arp_parse_skips_gateway(self) -> None:
        import sys

        sys.path.insert(0, _SRC)
        from tools.clumzy_hotspot_view import parse_hotspot_arp_text

        text = (
            'Interface: 192.168.137.1 --- 0x12\n'
            '  192.168.137.1         aa-aa-aa-aa-aa-01     dynamic\n'
            '  192.168.137.42        bb-bb-bb-bb-bb-bb     dynamic\n'
            '  192.168.1.50          cc-cc-cc-cc-cc-cc     dynamic\n'
        )
        rows = parse_hotspot_arp_text(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['ip'], '192.168.137.42')

    def test_zubcut_does_not_build_the_engine_window(self) -> None:
        self.assertFalse(os.path.isfile(os.path.join(_ROOT, 'src', 'gui', 'clumzy_mode_window.py')))
        build = _read('build.py')
        self.assertNotIn('clumzy_engine.dll', build)
        iss = _read('installer/ZubCut.iss')
        self.assertNotIn('clumsymode', iss.lower())
        self.assertNotIn('WinDivert', iss)


if __name__ == '__main__':
    unittest.main()
