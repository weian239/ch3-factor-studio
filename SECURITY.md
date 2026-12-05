# Security and data handling

This is a single-user loopback application. Do not expose its HTTP port to a network or use it as a multi-user hosted service.

API keys are held in server memory only. User factor files and the active factor selection are stored in the writable workspace. Uploaded strategy returns stay in memory, but exported reports include input returns. Optional AI requests require an explicit checkbox and contain selected statistical summaries and user-provided text. No external model is contacted by default.

Do not post keys, account information, proprietary returns, or private factor files in public issues. For software defects, provide a minimal synthetic example and the application version.
