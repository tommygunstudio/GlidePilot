# GlidePilot

**Learn a Mac app by voice, or ask GlidePilot to operate it for you.** GlidePilot is an experimental accessibility app for Apple Silicon Macs. It opens muted. You decide when to share and whether to give it control.

**[Download GlidePilot 0.11.3 build 85 for Mac](https://github.com/tommygunstudio/GlidePilot/releases/download/v0.11.3-build85/GlidePilot-0.11.3-build85-Apple-Silicon.zip)** · macOS 14 or later · Apple Silicon

[Install or update](#download-the-mac-app) · [Release notes](https://github.com/tommygunstudio/GlidePilot/releases/tag/v0.11.3-build85) · [SHA-256 checksums](https://github.com/tommygunstudio/GlidePilot/releases/download/v0.11.3-build85/SHA256SUMS.txt) · [Mac guide](GlidePilot/README.md) · [Run from source](#run-from-source)

## What’s new in build 85

Coming from build 75? The Mac app now opens directly into Live. The old compact and expanded dashboards have been retired.

### Learn with voice and drawings

Leave **Control my Mac** off, turn on **Spoken responses** and choose **Start sharing · view only**. Try asking *“Show me where to export this. Point to the first step and wait for me.”* You do the clicking. GlidePilot can explain what to do, draw a wordless arrow or check the result after you act.

- [Show me where](GlidePilot/README.md#show-me-where) works across displays, including visible floating palettes, menus and the desktop. Circles, arrows, labels and sketches let clicks pass through and leave keyboard focus alone. Live and paired MCP clients can see the rendered marks.
- Marks stay at their screen positions when you scroll, switch apps or mute the microphone. Say *“Clear the annotations”* or use **Session → Clear annotations**. **Ending Live sharing clears all marks in both modes.**

### Choose who handles requests

Choose a provider while muted, on the home screen or in [Settings → Action AI](GlidePilot/README.md#action-ai-on-mac). Both modes support guidance and optional control. OpenAI handles Live voice and video in both.

| Mode | Keys required | Drawings and desktop tasks |
| --- | --- | --- |
| **OpenAI only** (default) | OpenAI | Terra for view-only drawings. Auto, Terra, Sol or Astra for control. |
| **OpenAI + Claude** | OpenAI and Anthropic | Choose Haiku, Sonnet or Opus. Both providers bill separately. |

Settings has separate masked key fields and paid connection tests. You can switch modes without deleting saved keys. GlidePilot remembers each model choice and does not silently switch providers on failure.

### Speak naturally and continue a chat

- Mixed mode waits for a pause so it can hear the end of a request. *“Stop recording”* ends a clip. *“Stop”* interrupts work. To disconnect immediately, choose **End & mute**.
- Claude can correct an unavailable tool request before acting and make a final read-only check at the step limit. Interrupted requests cannot replay completed actions through a repeated delegation.
- If GlidePilot cannot confirm a chat delivery, a later spoken request can start a different draft in the same verified thread. GlidePilot checks that the message box is empty and reads back the new text before a separate send. The old delivery stays unconfirmed. [Chat safeguards and limits](GlidePilot/README.md#mac-chat-and-local-diagnostics)

## More ways to use GlidePilot

- [Local Navigation](GlidePilot/README.md#local-navigation) uses on-device English speech models without an API key. Enable **Control my Mac** and choose **Session → Start Local Navigation**. Try *“Open Safari”* and *“Page down.”*
- [Local MCP server](GlidePilot/README.md#local-mcp-server-for-mac) lets you pair Codex or another agent while Live is off. Verify the pairing code before granting access. MCP has separate control permissions.
- [Demo mode](GlidePilot/README.md#demo-mode) and [local recording](GlidePilot/README.md#local-window-and-display-recording) help you rehearse or record a silent clip of a window or display.
- [Task memory](GlidePilot/README.md#task-memory), [project notes](GlidePilot/README.md#project-memory) and [conversation search](GlidePilot/README.md#search-past-conversations) can help you resume earlier work. Review these optional features in **Settings → Memory**.
- [OpenAI model selection](GlidePilot/README.md#openai-live-action-model), [session length](GlidePilot/README.md#session-duration) and the estimated cost alert help you manage Live use.

## Before you start

- **Live sessions cost money.** You need an OpenAI API key with access to `gpt-live-1.2`. A ChatGPT subscription alone does not enable Live. Both API tests and drawing requests can incur charges.
- **Sharing sends every active display and microphone audio to OpenAI.** Close sensitive content first. Custom instructions and enabled memory can also be shared. In mixed mode, Anthropic receives delegated requests, recent speech transcripts, screenshots and tool results, which can include files or memory excerpts.
- **Mac control acts without per-step confirmation.** Nearby voices, misleading content and model mistakes can cause unintended actions, including typing in Terminal, sending messages or moving files to Trash. Try a disposable document first. Avoid sensitive tasks.
- **Plan how you will stop.** The app opens muted. Choose **End & mute** or press **Escape** with the GlidePilot panel focused. A spoken stop depends on network and model response. Ending a session cannot undo actions already taken. Sessions stop after five minutes by default. While muted, select **No time limit** in Settings to keep sharing until you stop or the service disconnects. This choice is saved. API charges continue while sharing. Spoken replies default to off.

## Download the Mac app

Build 85 runs on Apple Silicon Macs with macOS 14 or later. The ZIP includes Python and the on-device speech models. [Release notes](https://github.com/tommygunstudio/GlidePilot/releases/tag/v0.11.3-build85) · [SHA-256 checksums](https://github.com/tommygunstudio/GlidePilot/releases/download/v0.11.3-build85/SHA256SUMS.txt)

1. Download **[GlidePilot-0.11.3-build85-Apple-Silicon.zip](https://github.com/tommygunstudio/GlidePilot/releases/download/v0.11.3-build85/GlidePilot-0.11.3-build85-Apple-Silicon.zip)**.
2. Quit any previous version. Unzip the archive and move the entire **GlidePilot** folder to Applications. Keep both apps together. Open **GlidePilot.app**. The app is signed locally and has no Apple notarization. If macOS blocks the launch, review [Apple’s guidance](https://support.apple.com/en-us/102445). Only proceed if you trust the download.
3. For Live sessions, enter your OpenAI API key in **Settings**. Add an Anthropic key only for mixed mode. To remember the key across launches, quit GlidePilot and open the optional **GlidePilot Start.app** in the same folder. See the [Keychain guide](launcher/Keychain.md).
4. Choose a microphone. Grant microphone and screen recording access for sharing. View-only sharing works without full control or Accessibility. Mac control needs additional permission. macOS may request fresh permissions or Keychain approval after updating. Start with a blank document and keep **End & mute** within reach.

To verify the download, save [SHA256SUMS.txt](https://github.com/tommygunstudio/GlidePilot/releases/download/v0.11.3-build85/SHA256SUMS.txt) beside the ZIP. In that folder, run the following command and check for `OK`.

```sh
grep 'Apple-Silicon.zip$' SHA256SUMS.txt | shasum -a 256 -c -
```

The [media sources](https://github.com/tommygunstudio/GlidePilot/releases/download/v0.11.3-build85/GlidePilot-0.11.3-build85-Media-Sources.zip) are optional. You only need the Apple Silicon ZIP to run GlidePilot.

## Run from source

Use an Apple Silicon Mac running macOS 14 or later, Git and Python 3.12 with Tk. The steps below are for development. The Mac download includes its own Python runtime. From the repository root, confirm that `GlidePilot/app_version.py` contains `MAC_BUILD = 85`.

```sh
python3.12 -c 'import tkinter'
GLIDEPILOT_PYTHON=python3.12 bash GlidePilot/Launch.command
```

The launcher creates a project virtual environment, installs dependencies and generates two synthetic audio samples locally using the macOS Samantha voice. The optional offline speech models are separate. Live control works without those weights.

1. Open **Settings** and enter your own API key for this session. The app also reads `OPENAI_API_KEY` if already set. Keep keys out of source files and bug reports.
2. Select the microphone. Leave **Control my Mac** off to try viewing first. Starting a session requires microphone and screen recording permissions. macOS may identify the host as Terminal or Python. Check the named process before granting access.
3. When ready, choose **Start sharing**. Try asking *“What windows are open?”* Then **End & mute**.
4. To try actions, enable **Control my Mac** and grant the requested macOS control permission. Open an empty TextEdit document. Try *“Type green apple in the blank note.”* Check the result, then end sharing.

For a free first check, run the [offline tests](CONTRIBUTING.md#run-the-offline-tests). The [app guide](GlidePilot/README.md) also covers diagnostics, local builds and optional modes.

## How it works

| Part | Responsibility |
| --- | --- |
| [Stream panel](GlidePilot/stream_panel.py) and [Live connection](GlidePilot/live_api.py) | Capture audio and display frames, show captions and disconnect locally. |
| [Desktop session](GlidePilot/live_desktop.py) | Send the model fresh views and return each tool result. The model chooses the next step. |
| [Visual interaction](GlidePilot/visual_loop.py) and [display mapping](GlidePilot/display_map.py) | Convert points in the combined view or a close-up to Mac coordinates and check the target before input. |
| [Mac actions](GlidePilot/mac_actions.py) and [files](GlidePilot/file_service.py) | Operate windows, send input, launch apps and work with files the current user can access. |

Some controls can be covered or inaccessible. A focus change can cancel a click. A pause in speech can interrupt an unfinished action. A delivered click only confirms that macOS received input. Please check the outcome before repeating a request.

## Help make this usable

[Report a barrier](https://github.com/tommygunstudio/GlidePilot/issues/new/choose) or [contribute a change](CONTRIBUTING.md). Tell us what you tried, what got in the way and how you would know it worked. Leave out personal information, recordings, logs and API keys.

## Privacy and licensing

Read [security and privacy](SECURITY.md) before testing or reporting an issue. GlidePilot code is available under the [MIT license](LICENSE). The [third-party notices](THIRD_PARTY.md) describe the optional speech assets. GlidePilot is an independent project.
