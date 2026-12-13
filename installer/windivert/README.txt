WinDivert 2.x (LGPL).

Fetch the DLL and driver:

  pwsh -File installer\fetch_windivert.ps1
  pwsh -File tools\verify_windivert_bundle.ps1

The Clumzy engine build uses tools\ensure_windivert_sdk.ps1 and writes native\clumzy_engine\out\clumzy_engine.dll.
