# Historical dashboard reference

These instructions describe the retired snapshot interface in earlier builds. The current Mac app opens directly into Live. The older code remains available to run isolated diagnostics.

## Legacy snapshot and local voice mode

Open **Settings → ChatGPT and local voice**. The compact panel opens muted. Select **Live** to begin. Bring the app you want to use to the front. Speak naturally. There is no wake phrase. Try “Open up YouTube” followed by “Play the Doomsday movie review”, or ask about a document you have open. Use **Mute** or **End live** to end listening and cancel pending work. **Stop** cancels the current task and keeps listening. Double Escape also stops a running task.

While Live is enabled, nearby voices can trigger actions. The microphone runs locally. For general requests, GlidePilot sends the interpreted task and front-window images to ChatGPT via Codex, including newly selected apps. Each step uses a new screenshot and model request. Close private windows first. This consumes subscription quota. Live mode executes requested actions directly. Automatic decisions can be wrong.

Starting to speak while a model request is pending pauses it. A new direction uses a fresh view. Moving the pointer or typing during planning can pause the task too. Say “Resume” to continue. The compact view has a Stop button. Expand to review screenshots. The regular **Listen** button uses the local speech workflow. Permissions are under **Expand → Permissions**.

### Playback tests

- The source test tests/native_files.py builds a disposable receipt viewer, searches for and copies the app, then checks that macOS actually launched it and delivered a local note. It requires the Apple command line developer tools. No API call is made.

The bundle executable accepts `--check-video-grid`. It uses the real ChatGPT subscription with two synthetic screen images and a simulated video player. It replays a speech transcript without opening the mic.
- The separate --check-youtube test opens real YouTube results in Safari. It replays the previously recognized headset text and provides the earlier channel choice as context. ChatGPT via Codex identifies the visible result and channel, which must match a public link from that test session verified through YouTube oEmbed. The model cannot supply a URL or click. GlidePilot opens the validated link and checks motion in three captures of the video. The test sends a crop of the results and a sequence of player crops to ChatGPT, and the query and public video IDs to YouTube. It can change watch history. Use with private content out of view. The test uses screen recording and does not require microphone or input control. When Accessibility is available, the browser address must agree with the expected page. When URL information is unavailable, this limited test relies on a requested Safari navigation, Safari process identity, a stable window ID and bounds, and an exact page title match. This fallback never authorizes pointer or keyboard input.
- The original Live mode uses discrete speech turns and still images. It can miss speech or a title and can take several seconds per model action.

## Voice and screen context

On YouTube in Safari, say **“Play the Doomsday movie review”** or **“Play the second video.”** GlidePilot reads visible video links locally through macOS Accessibility. It compares spoken names, similar sounds and requested formats against titles, then checks the page and selection again. A clear match opens its YouTube watch link directly in Safari. YouTube may show an ad or require you to start playback. No screenshot goes to ChatGPT for this shortcut.

When two titles seem equally likely, answer with a title or position within 30 seconds. When no title matches a specific playback request, GlidePilot can send the recognized search terms to YouTube and check the results. A short answer to “Which video?” only selects from the current page. If Safari does not expose the page, you can use the normal shared-window workflow. This shortcut requires YouTube in the foreground or a request that names YouTube. Use **Stop** or **Mute** to cancel a pending lookup.

When you start a task, the selected provider receives the target app name, request, recent context and window image. **Act on requests without step prompts** is on by default for real targets. Clear this option in Model settings for manual review outside Live. Demo uses manual review by default.

## Start on Apple Silicon

1. Open **GlidePilot.app**. The local build includes Python 3.12, Tk, Pillow and PyObjC. The scripted offline Documents demo needs no API key or desktop permissions. The separate Demo mode recording test needs screen recording access. The app is signed locally and has no Apple notarization. If a downloaded copy is blocked, use the source instructions below.
2. To try the offline demo, select Demo in Model settings, enter a sample task and click **Start**. The simulated Documents window highlights a sample document. Check the red target and click **Approve**. Wait for **DONE**. You can also try **Reject**, edit the task, then click **Redirect** to request a new proposal. The demo always follows a scripted sequence.
3. Open **Model settings** for a real provider. **Done** retains your choices for this app session. Changing routes clears the key, resets the model and returns to Review mode. No credentials or route choices are saved on exit.
4. Use **Test vision** before granting screen access. It sends a generated image of three colored squares and a short task through the chosen model. The test excludes your screen, actual task and history. It costs one model request and requires a valid completion with the correct colors in order. A pass does not guarantee accurate desktop navigation.

### Enable real control

- In **Model settings**, choose a live route and click **Done**. Select **Permissions** and grant Screen & System Audio Recording / Screen Recording and Accessibility in macOS System Settings → Privacy & Security. Depending on how Python was installed and started, macOS may list Terminal, Python, or the launcher identity. Grant permissions only to the intended executable and restart GlidePilot (or Terminal if needed). Do not turn off SIP or Gatekeeper.
- Open a non-sensitive test app on **either display**, such as TextEdit with a blank document.
- Click **Choose target**, switch to the app within 3 seconds, wait for the dashboard to return, then enter a small task. For instance: “In this blank TextEdit document, type Hello from GlidePilot.”
- Direct mode runs steps immediately. A changed screenshot can cause GlidePilot to discard a stale action and observe again.
- Use **Compact view** to watch your actual desktop behind a small floating status panel. Expand it to review a proposed action against its screenshot.
- Use **Stop**, or double Escape in rapid succession (global stop polling is best-effort on macOS; keep the Stop button within reach). Use **Redirect** to supply an updated direction or answer a question. Stop does not undo actions already performed or retract data already sent.
- If the macOS permission check fails despite your settings, restart the launching app. Screen capture runs through Apple's `screencapture` utility and native input uses Quartz. macOS permission attribution varies by launch method. Do not approve permissions for unidentified binaries.

## Providers

| Route | Authentication | Billing / use |
|---|---|---|
| ChatGPT via Codex | Codex CLI signed in with ChatGPT | Codex usage on the signed-in plan. No API key fallback. |
| Claude subscription (CLI) | Existing login to Anthropic's installed Claude Code | Subscription limits; no OAuth tokens copied or extracted. See constraints below. |
| LM Studio (local) and Ollama (local) | Local model server, optional key | Uses a loopback server. Verify that the selected model runs locally. |
| LM Studio / Ollama / OpenAI-compatible | Locally running server; optional endpoint-specific key | Local inference can run without a paid API or cloud account. A hosted compatible endpoint has its own terms and billing. |
| Anthropic API | `ANTHROPIC_API_KEY` or in-memory field | API billing; eligible linked plan credits may apply. |
| Google Gemini API | `GEMINI_API_KEY` or in-memory field | AI Studio API quota / billing. |
| OpenAI API | `OPENAI_API_KEY` or in-memory field | API billing separate from ChatGPT subscription. |
| Demo | None | Offline simulated desktop. |

Do not reuse the password you use for a chat subscription as an API key. The selected model must support vision/image input and structured output through its specific interface. Model IDs are intentionally configurable rather than hard-coded to a release that may change.

### Use your ChatGPT subscription

Open **Model settings**, select **ChatGPT via Codex**, leave the model blank for the CLI default and choose **Test vision**. The app uses the official Codex CLI and checks the sign-in method before sharing a generated test image. If needed, sign in to ChatGPT using Codex first. The separate **OpenAI API** route uses API billing.

The adapter uses a temporary working directory and an ephemeral read-only request per image. It disables shell, browser, computer control and plugin features, and rejects unexpected tool events. The CLI handles authentication. A live task shares a front-window screenshot at each model step and consumes Codex usage. Do not run tasks with sensitive content visible.

To launch the Mac bundle directly into one live subscription check, run `GlidePilot.app/Contents/MacOS/GlidePilot --check-chatgpt`. This flag sends the generated test automatically. Normal launch starts in Demo. See [Codex authentication](https://developers.openai.com/codex/auth/) and [non-interactive mode](https://developers.openai.com/codex/noninteractive/).

### Claude Max / Claude Code

Install or update Claude Code using its official instructions: https://code.claude.com/docs/en/quickstart. In Terminal run `claude` and complete the normal login to your Claude plan. Then run `claude --version`. No app-specific subscription secret or account password is needed.

Choose **Claude subscription (CLI)**, model alias `sonnet` (or another available vision-capable alias) and start a task. The adapter launches a fresh restricted, noninteractive `claude -p` process per observation; it sends a JSON multimodal user message with the screenshot and task, not a request to use its filesystem or tools. All built-in tools and MCP servers are disabled, normal customizations are disabled, Chrome integration and CLI session persistence are off. Enterprise managed settings may still apply. The application strips common environment-variable API credentials and custom Anthropic service overrides in the child process. Verify the CLI is signed in to the intended plan and confirm usage in your Claude account.

Check [Claude Code CLI options](https://code.claude.com/docs/en/cli-reference) and [Claude plan usage](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan) before use. The CLI is installed separately. Use **Test vision** to check your CLI version, login and image support. The adapter fails if the required restricted flags are unavailable.

### Local vision models

1. Start a model server on this Mac and make a vision model available. The app does not download a model.
2. Choose **LM Studio (local)** for the [LM Studio API](https://lmstudio.ai/docs/developer/openai-compat) on port 1234 or **Ollama (local)** for the [Ollama vision API](https://docs.ollama.com/capabilities/vision) on port 11434. Adjust the port if needed.
3. Click **Find models**, choose a vision model from the list or enter its ID manually, then run **Test vision**. Model discovery lists text-only models too. The local routes restrict connections to loopback and disable proxies and redirects. The server can still forward data to another machine or a cloud service. Check its settings before sharing screenshots.
4. Use the combined OpenAI-compatible route for a custom HTTPS endpoint or a compatible local server. The official API routes use fixed destinations. No automatic provider switching occurs when quota runs out.

### Voice and guidance

GlidePilot opens muted. Click **Muted · Listen** or use **⌘⇧V** in GlidePilot. The microphone stays on until you mute or quit. No wake word. English speech recognition runs on this Mac without saving microphone audio. Anyone within earshot can issue commands. Keep passwords out of dictation and mute during private conversations.

With ChatGPT via Codex selected, try one sentence at a time. The recognizer keeps up to 350 ms of additional sound before speech in memory to reduce clipped first syllables. On the Soundcore headset, “Can you please open up YouTube?” worked when “Open YouTube” was missed.

For a window question, try “Please read the note in TextEdit.” With direct actions enabled, the front window and question go to ChatGPT immediately. Keep private windows closed.

- **“Open up YouTube.”** Opens YouTube in Safari. Other supported destinations include Google, Google Maps, Gmail, Wikipedia, GitHub, YouTube Music and ChatGPT. These requests open the site directly and share no window with ChatGPT.
- **“Open TextEdit.”** Launches the app. Common other apps include Safari, Notes, Finder and Calendar.
- **“Open TextEdit and write green apple.”** Creates a separate temporary note and opens it in TextEdit. Use Save As to keep it. The current implementation normalizes dictation to lowercase.
- **“In Safari, enter green apple in the note and click preview.”** Uses the front Safari window and acts on the request.
- In the optional manual review workflow, use **“Yes”** or **“No”** to review a proposal.
- **“Stop”** or double Escape stops a task. **“Mute microphone”** ends listening. Muting leaves a running Review task active. **Spoken replies** is optional. Drafts never speak a reminder.

Direct actions match a limited set of destinations and request patterns. Unsupported speech may appear as a caption or draft. Recognition is imperfect. Voice-started ChatGPT tasks default to direct actions. Opening a named app or website does not need Accessibility or screen recording permission. ChatGPT window tasks need both permissions.

Speech uses NVIDIA [Parakeet TDT 0.6B v2](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), converted to ONNX and quantized to int8 by the [sherpa-onnx project](https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models). The source release excludes model weights. See the [speech asset notes](../THIRD_PARTY.md). [Silero VAD](https://github.com/snakers4/silero-vad) detects speech locally. Its license is in speech_model/silero.LICENSE.

Run `GlidePilot.app/Contents/MacOS/GlidePilot --voice-test` for a local test using synthesized speech and simulated desktop targets. It never opens the microphone.


- The `point` action moves the mouse to a proposed location without clicking. The screenshot preview marks the proposed location. Use the passive annotation actions in Live for guidance without moving the pointer.

## Review mode, continuous mode and privacy

- Direct mode is on by default for real apps. The offline demo and optional manual review workflow retain review controls. Nearby speech, recognition errors and misleading screen content can cause unintended actions. Stay present and use Stop to interrupt.
- Every step is constrained to one whitelisted JSON action; there is no model-facing terminal, shell, AppleScript, arbitrary file I/O, or executable code tool. An untrusted screenshot must not alter the human's task. Validation rejects unknown action kinds/fields, out-of-range targets, malformed keys and control characters in typed text.
- Use **Choose target** to explicitly select the app for a live session. If an action switches to another app and the change is detected, the session stops. A fresh screenshot is captured before execution and compared against the original; a changed foreground application changes the target identity and blocks execution. Image-difference thresholds are heuristic, not a proof that an action is safe. Be ready to stop.
- No unattended or scheduled use. Do not operate on production systems, customer data, administrator settings, financial/payment accounts, or sensitive personal/identity information with this experimental build. Use a test account, test documents, and no sensitive open windows.
- Screenshot routes capture the selected app’s front window on either display. This can include areas under other windows. The model sees screenshot and task text; cloud routes receive them externally. Temporary PNG captures are removed, screenshots otherwise stay in application memory and are not exported automatically. Exported audit logs contain reasons and completion messages, which can themselves contain private information. The app generally masks typed values in action history, but they may be visible in screenshots or model-generated reasons.
- No API keys in on-disk app configuration. You can enter the key in memory or use provider environment variables. Provider usage still follows provider data retention and billing settings.
- A cancelled in-flight HTTP request may continue at the provider until it completes; the local supervisor ignores its stale output. Each route has a bounded model-step limit and timeouts. A completed input event cannot be undone automatically.

## Architecture

```
Human / Dictation --> Tk supervisor and review controls
                         |
   Capture front window using macOS screencapture
                         v
                selected vision provider
                         |
               one JSON visual proposal
                         v
     strict action parser + approval policy + stale check
                         |
     Quartz bounded desktop input (or no-op demo)
                         |
               capture again / verify visually
```

- `app.py`: native desktop UI and task loop; all Tk updates on the GUI thread.
- `core.py`: strict proposal protocol, prompt, approval policy and coordinate mapping.
- `desktop.py`: multi-display window capture, native mouse/keyboard, focus and screen comparison, offline demo.
- `providers.py`: Claude CLI and HTTP vision adapters.
- `tests/`: validation, coordinate mapping, cancellation, screenshot comparison, mocked API shapes, simulated CLI authentication and cancellation.

- `vision_check.py` builds a randomized image and checks the actual action protocol.
- `macos/` contains the native launcher and bundle builder.
