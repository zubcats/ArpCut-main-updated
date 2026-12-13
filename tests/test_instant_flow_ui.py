"""Flow toggles must paint optimistic UI before network / teardown work."""
from __future__ import annotations

import os
import sys
import unittest

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
_SRC = os.path.join(_ROOT, 'src')
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

_TESTS = os.path.dirname(os.path.abspath(__file__))
if _TESTS not in sys.path:
    sys.path.insert(0, _TESTS)
from _gui_source import load_main_window_source, methods_through, method_src


class TestInstantFlowUi(unittest.TestCase):
    def _main_py(self) -> str:
        return load_main_window_source()

    def test_paint_helpers_exist(self) -> None:
        src = self._main_py()
        self.assertIn('def _paint_flow_start_ui', src)
        self.assertIn('def _repaint_device_table_rows', src)
        self.assertIn('def _flush_gui_events', src)

    def test_lag_paints_before_deferred_arm(self) -> None:
        src = self._main_py()
        start = src[
            src.index('def startLagSwitch'): src.index("self._paint_flow_start_ui('lag', device)")
        ]
        self.assertIn('_sync_lag_timing_values_from_ui', start)
        self.assertIn("btnLagSwitch.setText('■ LAGGING')", start)
        self.assertNotIn('_refresh_lag_timing_from_dialog()', start)

    def test_dupe_paints_before_deferred_arm(self) -> None:
        src = self._main_py()
        full = methods_through('startDupe', 'dupe_remaining_ms')
        paint_at = full.index("self._paint_flow_start_ui('dupe', device)")
        deferred_at = full.index('QTimer.singleShot(0, _dupe_deferred_start)')
        self.assertLess(paint_at, deferred_at)
        # Optimistic button/status chrome must appear before paint helper / deferred arm.
        self.assertLess(full.index("btnDupe.setText('■ DUPE')"), paint_at)

    def test_percent_cut_paints_before_crossflow_teardown(self) -> None:
        src = self._main_py()
        toggle = src[
            src.index('def togglePercentCut'): src.index("self._paint_flow_start_ui('pctcut', device)")
        ]
        self.assertNotIn('_await_mitm_teardown_thread', toggle)
        self.assertNotIn('stopLagSwitch', toggle)
        self.assertNotIn('_resolve_flow_start_device', toggle)

    def test_percent_cut_instant_apply_before_deferred(self) -> None:
        src = self._main_py()
        start = src[
            src.index('def togglePercentCut'): src.index('QTimer.singleShot(0, _pctcut_deferred_start)')
        ]
        self.assertIn('_pctcut_instant_apply', start)
        self.assertLess(start.index('_pctcut_instant_apply'), start.index('_pctcut_start_gen'))
        deferred = src[
            src.index('def _pctcut_deferred_start'): src.index('QTimer.singleShot(0, _pctcut_deferred_start)')
        ]
        self.assertNotIn('_await_mitm_teardown_thread', deferred)
        self.assertIn('_resolve_flow_start_device', deferred)

    def test_percent_cut_off_paints_before_release(self) -> None:
        stop = method_src('stopPercentCut')
        # Paint OFF before network resume (Dupe parity) — avoids sticky ON chrome.
        self.assertLess(
            stop.index("btnPercentCut.setText(f'Percent Cut: {pct}%')"),
            stop.index('_pctcut_instant_resume'),
        )
        self.assertLess(
            stop.index('_pctcut_instant_resume'),
            stop.index('QTimer.singleShot(0, _finish_off)'),
        )
        resume = method_src('_pctcut_instant_resume')
        self.assertIn('killer.unkill', resume)
        self.assertIn('resume_percent_cut_live', resume)
        self.assertNotIn('_ensure_network_context_for_victim', resume)
        self.assertNotIn('reinforce_restore', resume)
        self.assertNotIn('_release_victim_arp_mitm_stack', resume)
        stop = method_src('stopPercentCut')
        self.assertIn('_pctcut_off_reinforce_now', stop)
        # Deferred ON must undo if OFF wins the race after apply.
        toggle = method_src('togglePercentCut')
        self.assertIn('_pctcut_undo_cancelled_arm', toggle)
        self.assertIn('_pctcut_start_cancelled', toggle)
        self.assertIn('click_preapplied', toggle)
        self.assertIn('reassert_poison', toggle)

    def test_kill_paints_before_schedule(self) -> None:
        src = self._main_py()
        toggle = method_src('toggleKill')
        paint = toggle.index('_paint_flow_start_ui')
        schedule = toggle.index('_schedule_kill_command')
        self.assertLess(paint, schedule)
        self.assertNotIn('clumsy_ics_lag_can_use_windivert', toggle)

    def test_kill_button_fast_mode_skips_plan_lookup(self) -> None:
        src = self._main_py()
        fn = method_src('_updateKillButtonState')
        fast_branch = fn[fn.index('fast: bool'): fn.index('is_active = self._kill_ui_shows_on')]
        self.assertIn('not fast', fast_branch)
        self.assertNotIn('_impairment_plan_for', fast_branch)

    def test_advanced_lag_optimistic_before_deferred(self) -> None:
        src = self._main_py()
        start = methods_through('start_mitm_shaping_from_advanced', '_await_mitm_teardown_thread')
        optimistic = start.index('self.mitm_shaping_active = True')
        deferred = start.index('QTimer.singleShot(0, _deferred_start)')
        self.assertLess(optimistic, deferred)


    def test_lag_block_apply_deferred(self) -> None:
        src = self._main_py()
        block = methods_through('_lag_phase_begin_block', '_lag_phase_begin_allow')
        self.assertIn('_lag_apply_block(cur)', block)
        self.assertNotIn('QTimer.singleShot(0, _lag_block_apply)', block)

    def test_lag_arming_countdown_on_click(self) -> None:
        src = self._main_py()
        start = src[
            src.index('def startLagSwitch'): src.index('QTimer.singleShot(0, _lag_deferred_start)')
        ]
        self.assertIn('_lag_phase_arming = True', start)
        self.assertIn("Arming…", start)
        self.assertIn('_lag_countdown_timer.start()', start)
        deferred = methods_through('_lag_deferred_start', '_lag_abort_start')
        self.assertNotIn('_await_mitm_teardown_thread', deferred)
        self.assertIn('_clear_explicit_kill_for_flow', deferred)
        self.assertIn('plan.use_windivert', deferred)
        self.assertIn('_lag_instant_preblock', methods_through('startLagSwitch', '_lag_abort_start'))

    def test_dupe_finish_deferred(self) -> None:
        src = self._main_py()
        self.assertIn('def _dupe_finish_from_countdown_sync', src)
        finish = methods_through('_dupe_finish_from_countdown', 'stopDupe')
        self.assertIn('QTimer.singleShot(0', finish)

    def test_dupe_wall_clock_starts_on_click(self) -> None:
        src = self._main_py()
        start = src[
            src.index('def startDupe'): src.index('QTimer.singleShot(0, _dupe_deferred_start)')
        ]
        self.assertIn('_arm_dupe_burst_wall_clock()', start)

    def test_percent_cut_lives_in_matching_teal_panel(self) -> None:
        src = self._main_py()
        self.assertIn("QGroupBox('Percent Cut Controls'", src)
        self.assertIn("setObjectName('groupPercentCutInline')", src)
        self.assertIn("setObjectName('groupInlineReserve')", src)
        self.assertIn('addWidget(self.groupInlineReserve, 7, 1, 1, 4)', src)
        self.assertIn('addWidget(self.groupPercentCutInline, 7, 5, 1, 4)', src)
        self.assertIn("QPushButton('Percent Cut: OFF', self.groupPercentCutInline)", src)
        self.assertNotIn('addWidget(self.btnPercentCut, 7,', src)
        self.assertIn('def _sync_lower_flow_chrome', src)
        self.assertIn('def _device_table_height_for_rows', src)
        self.assertIn('int(inner * 0.72)', src)
        self.assertNotIn('_udpTrickleBtnLeft', src)
        self.assertNotIn('_percentCutBtnLeft', src)
        self.assertIn('QGroupBox#groupPercentCutInline, QGroupBox#groupInlineReserve', src)
        self.assertIn('border: 1px solid {sel_bg}', src)
        # Lag and Dupe panels stay on the row above, unchanged.
        self.assertIn('addWidget(self.groupLagInline, 6, 1, 1, 4)', src)
        self.assertIn('addWidget(self.groupDupeInline, 6, 5, 1, 4)', src)


if __name__ == '__main__':
    unittest.main()
