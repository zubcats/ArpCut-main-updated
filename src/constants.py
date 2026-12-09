from os import path, environ
import sys

APP_BUNDLE_NAME = 'ZubCut'
APP_EXE_NAME = 'ZubCut.exe'
APP_DISPLAY_NAME = 'ZubCut'
AUTOSTART_REG_VALUE = 'ZubCut'
APP_USER_DATA_DIR = 'ZubCut'
# Update channel / feed settings (in-app updater + Settings button labels).
# Branch convention:  git `main`  -> stable / production builds (UPDATE_CHANNEL `main` in code)
#                     experimental -> tester builds (UPDATE_CHANNEL `experimental`)
#                     thea         -> Thea's Livebox build (UPDATE_CHANNEL `thea`)
# CI overwrites UPDATE_CHANNEL and APP_BUILD_TIME_ISO per branch; match your branch when developing.
UPDATE_CHANNEL = 'experimental'

# GitHub releases/API (update slug when the repository is renamed on GitHub).
GITHUB_REPO_SLUG = 'zubcats/ArpCut-main-updated'
GITHUB_RELEASES_BASE = f'https://github.com/{GITHUB_REPO_SLUG}/releases'

# Direct download URL for the latest installer package per channel (.exe).
# Single-line: CI copies .github/ci-blessed/constants.py then tools/ci_apply_build_constants.py patches these.
UPDATE_DOWNLOAD_URL_MAIN = f'{GITHUB_RELEASES_BASE}/download/stable-latest/ZubCut-Setup.exe'
UPDATE_DOWNLOAD_URL_EXPERIMENTAL = f'{GITHUB_RELEASES_BASE}/download/experimental-latest/ZubCut-Setup-experimental.exe'
UPDATE_DOWNLOAD_URL_THEA = f'{GITHUB_RELEASES_BASE}/download/thea-latest/ZubCut-Setup-thea.exe'
# UTC ISO timestamp when this binary was built (CI overwrites). Used to detect newer installers online.
APP_BUILD_TIME_ISO = ''
# Git commit baked into this binary (CI sets GITHUB_SHA). Used to detect stale CDN installers.
APP_BUILD_COMMIT = ''

# User data (Windows production path)
if sys.platform.startswith('win'):
    from zubcut_legacy_migrate import (
        legacy_documents_path_windows,
        legacy_settings_path_windows,
    )

    DOCUMENTS_PATH = path.join(environ.get('APPDATA', ''), APP_USER_DATA_DIR)
    _up = environ.get('USERPROFILE', '')
    OLD_DOCUMENTS_PATH = legacy_documents_path_windows(_up)
    OLD_SETTINGS_PATH = legacy_settings_path_windows(_up)
else:
    from zubcut_legacy_migrate import (
        legacy_documents_path_unix,
        legacy_settings_path_unix,
    )

    home = environ.get('HOME', '')
    DOCUMENTS_PATH = path.join(home, '.config', APP_USER_DATA_DIR)
    _darwin = sys.platform == 'darwin'
    OLD_DOCUMENTS_PATH = legacy_documents_path_unix(home, darwin=_darwin)
    OLD_SETTINGS_PATH = legacy_settings_path_unix(home, darwin=_darwin)
SETTINGS_PATH = path.join(DOCUMENTS_PATH, 'zubcut.json')
LICENSE_FILE_PATH = path.join(DOCUMENTS_PATH, 'zubcut-license.json')
# CI injects from secret LICENSE_PUBLIC_KEY_B64 (Ed25519 verify key, base64).
LICENSE_PUBLIC_KEY_B64 = ''
# Previous verify key (CI: LICENSE_PUBLIC_KEY_B64_PREV or PAID_LICENSE_PUBLIC_KEY_B64).
# New builds accept signatures from either key so existing accounts keep working.
LICENSE_PUBLIC_KEY_B64_PREV = ''
# License sign-in HTTPS URL. Override at runtime with ZUBCUT_LICENSE_SIGNIN_URL.
LICENSE_SIGNIN_URL = 'https://zubcut-license-signin.zubcats.workers.dev'
# Crash report HTTPS URL (POST /crash). Defaults to LICENSE_SIGNIN_URL; override with ZUBCUT_CRASH_REPORT_URL.
CRASH_REPORT_URL = LICENSE_SIGNIN_URL
# Optional shared secret for POST /crash (must match Worker secret CRASH_INGEST_TOKEN).
# CI injects from GitHub Actions secret CRASH_INGEST_TOKEN. Override with ZUBCUT_CRASH_INGEST_TOKEN.
CRASH_INGEST_TOKEN = ''

# Authenticode publisher pin for downloaded installers (SHA1 thumbprints, no spaces/colons).
# Empty = allow unsigned installers and skip the PowerShell Authenticode probe (no console flash).
# When set, updates require Status=Valid and a matching thumbprint (main + experimental).
# Override / extend at runtime with ZUBCUT_INSTALLER_PUBLISHER_THUMBPRINT (comma-separated).
INSTALLER_PUBLISHER_CERT_THUMBPRINTS: tuple[str, ...] = ()

# ZubCut Control Panel (admin app — own CI release tag; does not use ZubCut stable/experimental updaters)
CONTROL_PANEL_DISPLAY_NAME = 'ZubCut Control Panel'
CONTROL_PANEL_EXE_NAME = 'ZubCutControlPanel.exe'
CONTROL_PANEL_BUNDLE_NAME = 'ZubCutControlPanel'
CONTROL_PANEL_UPDATE_URL = (
    f'{GITHUB_RELEASES_BASE}/download/control-panel-latest/ZubCut-Control-Panel-Setup.exe'
)
CONTROL_PANEL_LEGACY_UPDATE_URL = (
    f'{GITHUB_RELEASES_BASE}/download/paid-license-manager-latest/ZubCut-License-Manager-Setup.exe'
)
CONTROL_PANEL_CLOUD_SYNC_PATH = path.join(DOCUMENTS_PATH, 'license-manager-cloud-sync.json')
CONTROL_PANEL_ADMIN_DB_PATH = path.join(DOCUMENTS_PATH, 'paid-license-admin.json')
CONTROL_PANEL_ADMIN_SIGNING_KEY_PATH = path.join(DOCUMENTS_PATH, 'paid-license-signing.key')
# Legacy names (older License Manager installs baked this URL into the EXE at build time)
PAID_LICENSE_MANAGER_UPDATE_URL = CONTROL_PANEL_LEGACY_UPDATE_URL
PAID_LICENSE_MANAGER_CLOUD_SYNC_PATH = CONTROL_PANEL_CLOUD_SYNC_PATH
PAID_LICENSE_ADMIN_DB_PATH = CONTROL_PANEL_ADMIN_DB_PATH
PAID_LICENSE_ADMIN_SIGNING_KEY_PATH = CONTROL_PANEL_ADMIN_SIGNING_KEY_PATH

# Extra legacy settings to migrate if zubcut.json is missing (Windows)
LEGACY_SETTINGS_CANDIDATES = []
if sys.platform.startswith('win'):
    _ad = environ.get('APPDATA', '')
    LEGACY_SETTINGS_CANDIDATES = [
        path.join(_ad, 'ZubCut', 'zubcut.json'),
        path.join(_ad, 'ZubCut', 'zubcut.json'),
    ]

TABLE_HEADER_LABELS = ['IP Address', 'MAC Address', 'Vendor', 'Type', 'Nickname']
SCAN_TABLE_COLUMN_MAC = 1
SCAN_TABLE_COLUMN_VENDOR = 2

# Experimental scan table: Me / Router rows — muted grey-green / dark sage (door trim reference).
ADMIN_DEVICE_TABLE_ROW_BG = '#5D706E'
ADMIN_DEVICE_TABLE_ROW_FG = '#eef1f0'
# Main status strip (lblleft HTML): victim block / kill / lag on / dupe burst — teal-grey swatch.
UI_LOG_VICTIM_BLOCK_FG = '#32716D'
# Kill / Lag / Dupe toolbar buttons + Settings / Lag / Dupe field borders & spin combo chrome.
UI_TOGGLE_BORDER_ACCENT = '#316E69'
# Scan table: selected data row (item brushes); device-count label — same teal grey-green swatch.
UI_TABLE_SELECTION_BG = '#316E69'
UI_TABLE_SELECTION_FG = '#f2f2f2'
# Clumsy mode (inline Ethernet) row — tan / golden selection, dark text (user reference swatch).
CLUMSY_INLINE_MAC = '02:00:00:00:CB:01'
CLUMSY_TABLE_ROW_BG = '#F5E6C8'
CLUMSY_TABLE_ROW_SEL_BG = '#E8A838'
CLUMSY_TABLE_ROW_HOVER_BG = '#EDD4A0'
CLUMSY_TABLE_ROW_FG = '#1a1a1a'
# Unkill, lag off, dupe finished, kill OFF — same sage as Me/Router row background.
UI_LOG_RESTORE_FG = ADMIN_DEVICE_TABLE_ROW_BG
# When a newer build is available: reuse the prior Me/Router strip green for Settings / main gear.
# Use object-name selectors so these beat app-level QPushButton#btnSettings / auxiliary-window rules.
UPDATE_AVAILABLE_PUSHBUTTON_QSS = (
    'QPushButton#btnUpdate { background-color: #1a3d28; color: #d8f0e4; font-weight: bold; '
    'border: 1px solid #2d5738; border-radius: 4px; }'
)
UPDATE_AVAILABLE_SETTINGS_GEAR_QSS = (
    'QPushButton#btnSettings { background-color: #1a3d28; color: #d8f0e4; font-weight: bold; '
    'border: 1px solid #2d5738; border-radius: 4px; }'
)

# Frameless / stylesheet corner radius (logical px); mask uses same value to avoid corner bleed.
WINDOW_CORNER_RADIUS_PX = 12

# Windows-only Npcap details (ignored on macOS/Linux)
NPCAP_URL = 'https://npcap.com/dist/npcap-1.87.exe'
# Legacy single-path constant (kept for older callers / diag labels).
# Prefer NPCAP_CANDIDATE_PATHS - Npcap always installs under System32/npcap;
# SysWOW64 holds the 32-bit copy on x64 Windows (see Npcap Users' Guide).
NPCAP_PATH = 'C:\\Windows\\SysWOW64\\npcap'
NPCAP_CANDIDATE_PATHS = (
    'C:\\Windows\\System32\\npcap',
    'C:\\Windows\\SysWOW64\\npcap',
)

GLOBAL_MAC = 'FF:FF:FF:FF:FF:FF'

DUMMY_ROUTER = {
    'ip': '192.168.1.1',
    'mac': 'FF:FF:FF:FF:FF:FF',
    'vendor': 'NONE',
    'type': 'Router',
    'name': '-',
    'admin': True
}

DUMMY_IFACE = {'name': 'NULL', 'mac': GLOBAL_MAC, 'guid': 'NULL', 'ips': ['0.0.0.0']}

HKEY_AUTOSTART_PATH = 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Run'

SETTINGS_KEYS = [
    'count', 'autostart', 'minimized', 'remember', 'killed', 'autoupdate', 'threads', 'iface', 'iface_before_clumsy', 'nicknames',
    'nickname_last_ip',
    'key_kill', 'key_lag', 'key_dupe', 'key_pctcut', 'key_trickle',
    'show_scan_mac_column', 'show_scan_vendor_column',
    'traffic_percent',
    'clumsy_mode',
    'clumsy_persist_across_restart',  # internal: keep clumsy_mode after Settings-driven restart
    'clumsy_topology',  # legacy; last path is stored in clumsy ICS state file on enable
    'mitm_delay_up_ms',
    'mitm_delay_down_ms',
    'mitm_cap_up_mbps',
    'mitm_cap_down_mbps',
    'mitm_delay_enabled',
    'mitm_cap_enabled',
    # Advanced Lag clumsy-style panel (mitm_adv_*); legacy mitm_* kept for migration.
    'mitm_adv_delay_on',
    'mitm_adv_delay_in',
    'mitm_adv_delay_out',
    'mitm_adv_delay_ms',
    'mitm_adv_jitter_on',
    'mitm_adv_jitter_in',
    'mitm_adv_jitter_out',
    'mitm_adv_jitter_ms',
    'mitm_adv_cap_on',
    'mitm_adv_cap_in',
    'mitm_adv_cap_out',
    'mitm_adv_cap_out_mbps',
    'mitm_adv_cap_in_mbps',
    'mitm_adv_loss_on',
    'mitm_adv_loss_in',
    'mitm_adv_loss_out',
    'mitm_adv_loss_pct',
    # Per-impairment schedule: timer on, lag ms, pause ms, repeat (lag+pause cycles), runs (−1 = ∞ cycles).
    'mitm_adv_delay_timer_on',
    'mitm_adv_delay_timer_lag_ms',
    'mitm_adv_delay_timer_pause_ms',
    'mitm_adv_delay_timer_repeat_forever',
    'mitm_adv_delay_timer_runs',
    'mitm_adv_jitter_timer_on',
    'mitm_adv_jitter_timer_lag_ms',
    'mitm_adv_jitter_timer_pause_ms',
    'mitm_adv_jitter_timer_repeat_forever',
    'mitm_adv_jitter_timer_runs',
    'mitm_adv_cap_timer_on',
    'mitm_adv_cap_timer_lag_ms',
    'mitm_adv_cap_timer_pause_ms',
    'mitm_adv_cap_timer_repeat_forever',
    'mitm_adv_cap_timer_runs',
    'mitm_adv_loss_timer_on',
    'mitm_adv_loss_timer_lag_ms',
    'mitm_adv_loss_timer_pause_ms',
    'mitm_adv_loss_timer_repeat_forever',
    'mitm_adv_loss_timer_runs',
    # One-shot migration: old "repeat forever" checkbox meant infinite cycles; runs=-1 now.
    'mitm_adv_timer_schema_v2',
    # Diagnostics: prints per-step Kill ON/OFF timings to the log box when True.
    'debug_kill_timing',
    # When True, uncaught errors are uploaded automatically (user can still send manually on failure).
    'crash_report_auto_send',
    'udp_trickle_port',
    'udp_trickle_packets',
    'udp_trickle_interval',
    'udp_trickle_in',
    'udp_trickle_out',
    # Thea builds: Livebox admin password. Username sent to the box is always admin.
    'livebox_admin_password',
]

# key_* stored as QKeySequence PortableText (e.g. L, M, P or Ctrl+L)
# show_scan_* default False: MAC / Vendor columns hidden until enabled (header or table context menu).
# clumsy_mode default False; cleared on cold start (quit + relaunch), not after Settings restart.
# iface_before_clumsy: last Settings iface before enabling Clumsy; restored when Clumsy is turned off.
# nicknames / nickname_last_ip: keys are MAC|subnet (e.g. aa:bb:cc:dd:ee:ff|192.168.137) for per-network names.
# mitm_*: legacy Advanced Lag keys; mitm_adv_* clumsy-style rows (caps in Mbps).
SETTINGS_VALS = [
    25,
    False,
    True,
    False,
    [],
    True,
    12,
    '',
    '',
    {},
    {},
    'L',
    'M',
    'P',
    'K',
    'T',
    False,
    False,
    50,
    False,
    False,
    'hotspot',
    0,
    0,
    0.0,
    0.0,
    True,
    True,
    # mitm_adv_* defaults: rows off; In/Out checked so enabling a row is one click.
    False,
    True,
    True,
    0,
    False,
    True,
    True,
    0,
    False,
    True,
    True,
    0.0,
    0.0,
    False,
    True,
    True,
    0,
    False,
    1000,
    1000,
    True,
    -1,
    False,
    1000,
    1000,
    True,
    -1,
    False,
    1000,
    1000,
    True,
    -1,
    False,
    1000,
    1000,
    True,
    -1,
    False,
    False,
    False,
    0,
    20,
    1000,
    True,
    True,
    '',
]
