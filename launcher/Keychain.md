# Saved API keys on Mac

Keep **GlidePilot Start.app** beside its matching **GlidePilot.app**. The launcher verifies the app identifier and signed build hash before passing keys. Open GlidePilot Start to load saved keys into a new, muted app instance. Launching the bare app skips this step.

- **OpenAI** is required for Live. Use the first-launch prompt, hold Option while opening GlidePilot Start or use **Settings → Manage saved key** by the OpenAI field. Saving can restart GlidePilot. The login Keychain item is **GlidePilot OpenAI API key**.
- **Anthropic** is optional. Select **OpenAI + Claude** in Settings. Use **Manage saved key** by the Anthropic field to enter it in the launcher's secure prompt. The separate item is **GlidePilot Anthropic API key**. Quit and reopen via GlidePilot Start to load it.
- Typing into the masked Settings fields applies only to the current run. To keep a key, enter it separately in the corresponding launcher prompt. The launcher passes OPENAI_API_KEY and optionally ANTHROPIC_API_KEY through the process environment. Child processes can inherit environment variables. No Mac-wide login variable is set.

Use **Forget Key** in the corresponding prompt to remove only the local saved copy. Quit open instances to clear loaded copies. Revoke a key through its provider if needed. A newly signed launcher may require macOS approval for existing items.
