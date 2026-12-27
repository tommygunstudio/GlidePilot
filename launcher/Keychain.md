# Saved API keys on Mac

Open **GlidePilot.app** or its matching **GlidePilot Start.app**. Both open the same muted app. GlidePilot reads the two independent, local login Keychain items on launch. The optional launcher checks the app identifier and signed build hash before opening the app.

1. While sharing is stopped, open **Settings**. Paste your OpenAI project key in **OpenAI API key** and choose **Save to Keychain**.
2. For mixed mode, choose **OpenAI + Claude**. Paste the Anthropic key in its own masked field and choose **Save to Keychain** beside **Test Claude**. Saving makes no API calls.
3. Look for **Saved in your Mac Keychain**. Both keys work immediately. OpenAI only leaves the Anthropic item intact and sends no requests to Anthropic.

Unsaved edits apply only to the current run. Clearing a field never deletes the saved item. To replace a key, select its entire contents, paste the new key and save. **Forget key…** asks before removing that provider’s local copy. This cannot revoke the key with its provider.

The item names remain **GlidePilot OpenAI API key** and **GlidePilot Anthropic API key** across updates. A new signature may require macOS approval to access an existing item. If access fails, use **Retry Keychain** after unlocking your Mac. Only approve the expected app. A key previously entered just for one run must be saved once.

Before loading Python, the packaged app checks that its files are unchanged since signing. It refuses to open if they were edited. The packaged app accesses Keychain in process. No saved key goes into launcher arguments, environment variables, preferences or logs. Source runs and diagnostic tests do not automatically read the login Keychain. Explicit environment keys override the corresponding field for that run only.
