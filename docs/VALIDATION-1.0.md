# Version 1.0.0 validation

Validation date: 2026-12-05. Local build: Windows 11 x64, CPython 3.13.2, PyInstaller 6.22.3. Exact build dependencies are in `requirements-build-lock.txt`.

## Completed locally

- 13 automated tests pass. They cover independent OLS and explicit Bartlett HAC calculations, normal-reference p values, monthly accounting, rolling samples, CSV units/NAV, factor validation and persistence, data-source mixing guards, AI evidence integrity and HTTP origin/host handling.
- The portable EXE was extracted from the actual release ZIP into a directory containing Chinese characters and spaces. Its self-test exited successfully, loading all five web assets, computing 72 months and 37 rolling windows, generating local evidence, and initializing the bundled Tcl/Tk runtime.
- Browser checks passed for default startup, synthetic-data labels, local AI evidence, factor CSV mapping/import, blocking synthetic strategies against imported factors, strategy CSV import and 72-month analysis, and restoring the synthetic demonstration.
- Public source and ZIP inventories were inspected. The archive contains no workspace, runtime logs, API keys, commercial prices, private research results or third-party factor datasets. Only generated synthetic examples are included.

## Release artifact

`CH3FactorStudio-1.0.0-windows-x64.zip`

- Size: 69,347,051 bytes.
- SHA-256: `79bf52acd01cc6bf54100114bf40047cc7a7a47d60b682c8e83c7f8adfce7228`.

The same checksum is distributed as `SHA256SUMS.txt`. GitHub Actions independently runs tests on Windows and Linux; consult the commit's workflow status for the current result.

## Limits

No real DeepSeek account was used in this validation. A user must configure their own key and verify account/network availability. Model prose remains subject to human review. No live investment or real-market performance claim is made. The executable is unsigned and is not claimed to have been tested on every Windows installation.
