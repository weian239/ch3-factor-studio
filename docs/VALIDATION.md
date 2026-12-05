# Version 1.1.0 native desktop validation

Validation date: 2026-12-05. Windows 11 x64, CPython 3.13.2, PyInstaller 6.22.3, PySide6 Essentials 6.12.1. Exact versions are recorded in requirements-build-lock.txt.

- 20 local tests pass: independent OLS/Bartlett HAC checks, import and data-source handling, native tables/charts, native CSV dialogs, asynchronous stale-result rejection, model-review rendering/failure recovery, and safe report export.
- The actual Windows portable ZIP was extracted into a directory containing Chinese characters and spaces. Its EXE self-test exited successfully with 72 months, 37 rolling windows, five native tabs, local evidence diagnosis, native QPainter rendering and HTML/CSV/JSON exports.
- The native entry point imports neither webbrowser nor http.server. The self-test patches Python socket binding to fail and verifies no listener is started. The program directly invokes the local analysis functions.
- The archive contains no WebEngine, WebView2, Chromium or web-interface static directory. Qt DLLs and required runtime components are included. No Windows font files are redistributed.
- Only synthetic sample data are distributed; no API keys, private research returns, runtime workspaces or commercial prices are included. Qt open-source license texts and notices are included.

Artifact: `CH3FactorStudio-1.1.0-windows-x64.zip`

- Size: 96,243,322 bytes.
- SHA-256: `6ef7896d89fac57417918aaf78e583023ade68c49a785809ce766df48381d604`.

GitHub Actions runs the same tests on Windows and Linux; consult the commit's current workflow status. The Windows application is the released desktop target; Linux CI uses Qt offscreen mode.

No real DeepSeek account call was made. AI interface tests use mock responses and do not establish model quality, account balance or future investment performance. The executable is unsigned. Earlier browser-launcher validation is retained in VALIDATION-1.0.md for historical reference.
