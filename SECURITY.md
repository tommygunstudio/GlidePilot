# Security and privacy

GlidePilot is experimental software with broad desktop access. Run only code you trust. Use an isolated test account with disposable files when developing. Keep secrets, private messages and work accounts off all shared displays.

While sharing, saved custom instructions, microphone audio and screen video go to OpenAI. Control can add detailed images, tool results, visible Accessibility labels, roles, states, bounds, filenames and paths. Local Navigation runs separately and keeps microphone audio, recognition and display captures on the device. Nearby speech can trigger its allowlisted commands. An app opened by a local command can have its own network activity. A malicious instruction in visible content or nearby speech could influence actions. Never speak a password into a live session. Use **End & mute** before entering credentials. Ending a session stops future input and cannot recall earlier actions.

**OpenAI only** uses one API key. In **OpenAI + Claude**, OpenAI still receives Live voice and video. Anthropic also receives delegated speech transcripts, recent speech, a fresh screenshot, display layout and tool results. Control tasks can share instructions, file results and enabled memory. Drawings appear in Live video and MCP observations. Avoid private information in labels. See [provider settings](GlidePilot/README.md#action-ai-on-mac).

View-only Live can draw but has no input tools. It does not revoke existing macOS grants. A separate [MCP connection](GlidePilot/README.md#local-mcp-server-for-mac) can control apps even with Live off. Check the pairing code. Auto-approval allows any process running under your Mac login to connect first, including after a disconnect. Choose **Stop MCP Server** to prevent reconnection.

The local event journal at `~/Library/Logs/GlidePilot` records diagnostic categories and timing. Optional detailed logs can contain private transcripts, typed text, paths, window information and tool results. Credential filtering cannot detect every secret. Review individual events before sharing. Never attach a full session log, audit export, screenshot, API key or recording to a public issue.

On Mac, `~/Library/Application Support/GlidePilot/` contains local settings, custom instructions and optional task summaries in `recent-tasks.json`. With memory enabled, Live can send summaries to OpenAI. Conversation search can also send excerpts from retained local journals during Live control. Clearing memory leaves journals in place. Project memory stores speech-derived phrases and model summaries in the separate local file `Memory/projects.sqlite3` under the same settings directory. This file is unencrypted. Selected notes can go to OpenAI at Live startup and during tool lookups. Automatic filtering is incomplete. Clear projects separately under **Settings → Memory → Projects**. Disable task memory and detailed logging before a private session. Never include the memory database or journal files in an issue or release.

Mac recordings in `~/Movies/GlidePilot/` are silent. A full display recording can include private windows, alerts and Demo mode captions. **Mute mic** leaves display sharing, recording and desktop control active. Choose **End & mute** and verify recording has stopped before signing in or entering credentials. In direct chat mode the model can overwrite drafts and submit messages without an additional local prompt.

## Scheduled work

Proactive Mode saves goals, recent results and mission progress in plain text in `~/Library/Application Support/GlidePilot/Proactive/goals.json`. Keep that file private. Reminders can speak aloud. Local Voice goals uses on-device recognition. Live goals sends microphone audio to OpenAI. A brief sends the objective and up to 12 KB of a selected text file. Desktop tasks and missions can send all displays and act in private apps with Live off. Shortcuts run with your privileges. Review their effects first.

Watch goals applies to all saved goals. Full autonomy enables eligible automatic tasks until quit, including recently due work. Use the plane menu to stop a run or disarm automatic work. Ending Live alone does not disarm scheduled tasks. Verify partial results before restarting a blocked task.

## Reporting a security problem

Use the repository's **Security → Report a vulnerability** option if available. If it is unavailable, open a public issue titled “Private security contact requested” with no technical details. Wait for a maintainer to arrange a private channel. Share only a minimal reproduction using fictional data. If a credential was exposed, revoke it at the provider promptly.
