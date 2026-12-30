# GlidePilot

**Learn a Mac app by voice, or ask GlidePilot to operate it for you.** GlidePilot is an experimental accessibility app for Apple Silicon Macs. It opens muted. You decide when to share and whether to give it control.

**[Download GlidePilot Build 115 for Mac](https://github.com/tommygunstudio/GlidePilot/releases/download/build-115/GlidePilot-115-Apple-Silicon.zip)** · macOS 14 or later · Apple Silicon

[Install or update](#download-the-mac-app) · [Release notes](https://github.com/tommygunstudio/GlidePilot/releases/tag/build-115) · [SHA-256 checksums](https://github.com/tommygunstudio/GlidePilot/releases/download/build-115/SHA256SUMS.txt) · [Mac guide](GlidePilot/README.md) · [Run from source](#run-from-source)

## Build 116 on this branch

Live can use a public topic from a recent request you made when you ask a follow-up. The action model chooses whether to search after considering the conversation and screen. GlidePilot checks the proposed query locally. Unfamiliar or sensitive details can require your approval. You can turn off public web search in Settings.

In continuous Live, the action model can silently skip speech meant for someone else or another app’s dictation. Your next request needs no wake word. For a direct shutdown, say “End and mute” or “Please disconnect the voice assistant now.” Check that Start returns.

Routine navigation and editing can proceed without a confirmation. A clear instruction for the exact commitment can authorize it. Otherwise, review the proposed action and answer by voice or use the approval panel. After an interruption, GlidePilot checks a fresh view before continuing.

## What’s new in build 115

**Keep the conversation going.** Start Live and say “Circle Search.” Then say “Clear the circle.” You can give direct commands and follow-ups without repeating GlidePilot’s name. If you’ve just spoken to someone else, use a clear screen request or say “GlidePilot” once.

| Try saying | What happens |
| --- | --- |
| “Where did you get that?” | Hear the source of a recent verified public answer. Open **Last research and sources…** to inspect the links. |
| “Check online again.” | GlidePilot keeps the last public question. If the first lookup couldn’t verify the answer, the retry looks for different evidence. |
| “Scroll down three times and read a visible marker.” | With **Control my Mac** on, GlidePilot checks the window between scrolls. A stalled scroll leaves the next command available. |
| “Talk me through it.” | Get spoken guidance as you go. Otherwise Live holds back speculative commentary while Claude works. |
| “End and mute.” | GlidePilot ends sharing and verifies that the microphone and connection closed. |

If an action is interrupted, GlidePilot can inspect the screen and continue with other work. It still checks for an accidental repeat of an uncertain action in the same window. During downloads it can watch for file changes without repeatedly asking Claude.

**Side conversations.** GlidePilot tries to ignore remarks meant for someone else. It can misjudge who you’re addressing. Your mic still streams while sharing, so mute it for privacy.

**Costs and privacy.** Public web search is on by default. Each lookup can use up to two searches through Claude in mixed mode or OpenAI Terra in OpenAI-only mode. Searches cost about US$0.01 each plus tokens. AI speech check is off by default. Enabling it lets OpenAI transcribe up to 12 seconds of already shared audio again for a software question, at an estimated US$0.0045 per minute of audio. Both settings are under **Action AI**. Keep personal information out of web queries.

[Voice search guide](https://glidepilot.tommygunstudio.com/voice.html#public-search) · [Search settings and limits](GlidePilot/README.md#public-questions-in-build-115) · [Full release notes](https://github.com/tommygunstudio/GlidePilot/releases/tag/build-115)

## Try Quick Command

**One shortcut, one spoken request.** With **Control my Mac** off, tap **Control–Option–Space**, confirm sharing if prompted and wait for **Listening**. Say *“Show me where to export this document.”* Pause for about a second. GlidePilot closes the mic, points out the control and ends sharing after the reply. Tap the shortcut again or choose **Cancel** to stop early. For a longer conversation, choose **Start**.

- **Speak naturally.** [Quick Command](GlidePilot/README.md#quick-command-in-mac-build-115) streams your words to OpenAI Live as you speak. Tools wait until you finish. There’s no typing or Return key.
- **Hear the whole answer.** Turn on **Spoken responses** for your OpenAI Live voice in either OpenAI-only or mixed Claude mode. GlidePilot checks the audio output again when the mic closes, including when a Bluetooth headset switches modes. It waits for playback to finish before disconnecting.
- **Choose your shortcut.** Open **Quick Command settings** from the menu bar paper plane to change or disable the shortcut, enable Open at login or ask for confirmation again.

**Quick Command is a paid Live session.** Once enabled, tapping starts sharing all active displays, microphone audio and enabled context with OpenAI. Claude also receives delegated requests, recent speech and screenshots in mixed mode. [Review sharing and controls](#before-you-start) before trying it.

## Try a mission without an API key

Use the paper plane in the Mac menu bar to open **Proactive Mode**. Start with **Missions → Sort copies**, choose a small test folder, select **Start now** and **Ask first**, then save. Turn on **Watch goals** and approve the run. Check the new **GlidePilot Sorted** folder. This uses no API and keeps the originals.

| Try this | How it works |
| --- | --- |
| [Schedule a goal](https://glidepilot.tommygunstudio.com/proactive.html) | Run a folder report, a Shortcut or an AI brief at a chosen time or when something changes. |
| [Set a reminder by voice](https://glidepilot.tommygunstudio.com/voice-goals.html) | Use local English recognition, check the preview and confirm. Choose voice, chime and floating alerts independently. |
| [Sort copies](https://glidepilot.tommygunstudio.com/sort-copies.html) | Group local files by type and verify the copies. |
| [Delegate a desktop mission](https://glidepilot.tommygunstudio.com/missions.html) | Give Terra a goal and a success condition. Inspect checkpoints, evidence and blockers. Named TextEdit files get an extra saved-text check. |
| [Learn with visual guides](https://glidepilot.tommygunstudio.com/walkthroughs.html) | Ask for a numbered tour, a floating chart or a close-up while you keep the mouse. |

**Automatic work is optional.** Select Automatic on a goal and enable Full autonomy until quit. Leave the app idle on Home and the Mac awake and unlocked. Check every saved goal first. An AI brief sends text to OpenAI. Desktop work can send all displays and act in private apps. Missions can schedule two follow-ups per occurrence. The AI allowance counts runs, not dollars. [Limits and controls](GlidePilot/README.md#proactive-mode)

The [menu bar overlay](GlidePilot/README.md#menu-bar-and-overlay) opens muted. Choose **Full app** to see the main window. The main app can now save and load [Keychain credentials](launcher/Keychain.md) directly. Choose a [Live language](GlidePilot/README.md#live-language) in Settings. Mixed mode handles pauses and corrections, and MCP adapters detect app replacement.

## Live voice and desktop tools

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

### Review a thread or correct a draft

Ask GlidePilot to [read a thread](GlidePilot/README.md#long-thread-reviews) with control on. Read-only scrolling checks for progress and stops at an edge or a stall. In supported chat editors, “Fix the typo” checks the edited draft on screen. “Undo that” can restore the prior text while the draft still matches. Neither request sends the message.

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
- **Plan how you will stop.** The app opens muted. Choose **End & mute** or press **Escape** with the GlidePilot panel focused. Spoken requests depend on network access and accurate transcription. “Stop” interrupts the task and leaves sharing active. The **Mute mic** button pauses microphone input while sharing and billing continue. Ending a session cannot undo actions already taken. Ongoing Live sessions stop after five minutes by default. Quick Command ends after one request and has a two-minute limit or your shorter timer. While muted, select **No time limit** in Settings to keep sharing until you stop or the service disconnects. This choice is saved. API charges continue while sharing. Spoken replies default to off.

## Download the Mac app

Build 115 runs on Apple Silicon Macs with macOS 14 or later. The ZIP includes Python and the on-device speech models. [Release notes](https://github.com/tommygunstudio/GlidePilot/releases/tag/build-115) · [SHA-256 checksums](https://github.com/tommygunstudio/GlidePilot/releases/download/build-115/SHA256SUMS.txt)

1. Download **[GlidePilot-115-Apple-Silicon.zip](https://github.com/tommygunstudio/GlidePilot/releases/download/build-115/GlidePilot-115-Apple-Silicon.zip)**.
2. Finish active work, disconnect MCP clients and quit any previous version. Unzip the archive and move the entire **GlidePilot** folder to Applications. Keep both apps together. Open **GlidePilot.app**. Look for the paper plane in the menu bar. The app is signed locally and has no Apple notarization. If macOS blocks the launch, review [Apple’s guidance](https://support.apple.com/en-us/102445). Only proceed if you trust the download.
3. For Live sessions, enter your OpenAI API key in **Settings**. Add an Anthropic key only for mixed mode. Choose **Save to Keychain** for each key you want to keep. See the [Keychain guide](launcher/Keychain.md).
4. Choose a microphone. Grant microphone and screen recording access for sharing. View-only sharing works without full control or Accessibility. Mac control needs additional permission. macOS may request fresh permissions or Keychain approval after updating. Start with a blank document and keep **End & mute** within reach.

To verify the download, save [SHA256SUMS.txt](https://github.com/tommygunstudio/GlidePilot/releases/download/build-115/SHA256SUMS.txt) beside the ZIP. In that folder, run the following command and check for `OK`.

```sh
grep 'Apple-Silicon.zip$' SHA256SUMS.txt | shasum -a 256 -c -
```

The [media sources](https://github.com/tommygunstudio/GlidePilot/releases/download/build-115/GlidePilot-115-Media-Sources.zip) are optional. You only need the Apple Silicon ZIP to run GlidePilot.

## Run from source

Use an Apple Silicon Mac running macOS 14 or later, Git and Python 3.12 with Tk. The steps below are for development. The Mac download includes its own Python runtime. From the repository root, confirm that `GlidePilot/app_version.py` contains `MAC_BUILD = 115`.

```sh
python3.12 -c 'import tkinter'
GLIDEPILOT_PYTHON=python3.12 bash GlidePilot/Launch.command
```

The launcher creates a project virtual environment, installs dependencies and generates two synthetic audio samples locally using the macOS Samantha voice. The optional offline speech models are separate. Live control works without those weights.

1. Open **Settings** and enter your own API key for this session. The app also reads `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` from its launch environment when present. Keep keys out of source files and bug reports.
2. Select the microphone. Leave **Control my Mac** off to try viewing first. Starting a session requires microphone and screen recording permissions. macOS may identify the host as Terminal or Python. Check the named process before granting access.
3. When ready, choose **Start sharing**. Try asking *“What windows are open?”* Then **End & mute**.
4. To try actions, enable **Control my Mac** and grant the requested macOS control permission. Open an empty TextEdit document. Try *“Type green apple in the blank note.”* Check the result, then end sharing.

For a free first check, run the [offline tests](CONTRIBUTING.md#run-the-offline-tests). The [app guide](GlidePilot/README.md) also covers diagnostics, local builds and optional modes.

## How it works

| Part | Responsibility |
| --- | --- |
| [Quick Command](GlidePilot/quick_voice.py) and [shortcut](GlidePilot/command_shortcut.py) | Listen for one request, close the microphone before tools run and wait for reply playback. |
| [Stream panel](GlidePilot/stream_panel.py) and [Live connection](GlidePilot/live_api.py) | Capture audio and display frames, show captions and disconnect locally. |
| [Desktop session](GlidePilot/live_desktop.py) | Send the model fresh views and return each tool result. The model chooses the next step. |
| [Visual interaction](GlidePilot/visual_loop.py) and [display mapping](GlidePilot/display_map.py) | Convert points in the combined view or a close-up to Mac coordinates and check the target before input. |
| [Mac actions](GlidePilot/mac_actions.py) and [files](GlidePilot/file_service.py) | Operate windows, send input, launch apps and work with files the current user can access. |

Some controls can be covered or inaccessible. A focus change can cancel a click. A pause in speech can interrupt an unfinished action. A delivered click only confirms that macOS received input. Please check the outcome before repeating a request.

## Help make this usable

[Report a barrier](https://github.com/tommygunstudio/GlidePilot/issues/new/choose) or [contribute a change](CONTRIBUTING.md). Tell us what you tried, what got in the way and how you would know it worked. Leave out personal information, recordings, logs and API keys.

## Privacy and licensing

Read [security and privacy](SECURITY.md) before testing or reporting an issue. GlidePilot code is available under the [MIT license](LICENSE). The [third-party notices](THIRD_PARTY.md) describe the optional speech assets. GlidePilot is an independent project.
