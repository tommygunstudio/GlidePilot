# GlidePilot Build 122 for macOS

> [Download build 118 for Apple Silicon](https://github.com/tommygunstudio/GlidePilot/releases/download/build-118/GlidePilot-118-Apple-Silicon.zip) (macOS 14 or later) · [Installation instructions](https://github.com/tommygunstudio/GlidePilot#download-the-mac-app) · [Run from source](#run-from-source-on-a-mac)

[Quick Command](#quick-command-in-mac-build-118) · [End Live by voice](#undo-and-disconnect) · [View-only lessons and drawings](#show-me-where) · [Release notes](https://github.com/tommygunstudio/GlidePilot/releases/tag/build-118) · [SHA-256 checksums](https://github.com/tommygunstudio/GlidePilot/releases/download/build-118/SHA256SUMS.txt)

## Spoken approvals in build 122

In continuous Mac Live, one spoken approval can carry through a matching confirmation dialog for a named deletion, shutdown or restart. GlidePilot checks the app, window, document and named target again at each step. For Azure resource groups it checks the subscription and group in the portal address. A VM approval never covers its resource group. A changed or unclear target, a repeated step, an uncertain result, a new spoken turn or more than 60 seconds ends that approval. Payments and sends keep their existing checks.

When Claude hears “Yes” on a pending review or a blocked task, it keeps the original goal in context. On an Azure VM creation form, Claude can recheck a reported blocker once before requesting a spoken decision about usage charges. A request with a price limit still requires evidence that the limit is met.

## Remote typing and recovery in build 121

When a click reaches a remote window but macOS cannot identify a text field, GlidePilot can check the caret and enter the text without replaying the click. It withholds Return and checks the visible result. If typing may already have started, it protects against repeating it. Credentials still require direct entry.

Claude can use up to 12 additional successful screen observations or zooms after input during a mixed task. The action limit and time limit stay the same. A task that reaches the limit shows the reason. The shutdown log distinguishes local closure from a server acknowledgement.

## Voice approvals in build 120

During a spoken Live session, keep working in the foreground app. GlidePilot asks for decisions by voice and shows the question in its existing controls. Say “Yes” or “No” without reaching for an approval window. On Azure VM creation pages it distinguishes validation, starting a metered VM and paying a fixed checkout total.

## Smoother Live control in build 119

GlidePilot recognizes native tabs, window buttons and common navigation controls without a second model call. It can open a context menu on the Dock or an unlabelled canvas and refreshes the view before the first scroll in a read-only sequence. If the window or focus changes, scrolling stops.

When GlidePilot asks for approval, say “Yes” or “No”. GlidePilot gives the details so you don't have to repeat them. It reads native macOS lists of checkout details and draft recipients and rechecks the target before acting.

## Live conversation

Ask “Look up the Boston Marathon.” Then ask “What day is it on?” GlidePilot can reuse the answer or look up the same public topic again. The action model considers your request, recent conversation and screen before choosing whether to search.

| During Live | What to expect |
| --- | --- |
| You pause to dictate into another app | GlidePilot tries to stay quiet. Give your next command without a wake word. |
| GlidePilot asks for approval | In continuous Live, listen for the question and answer by voice. Say “No” to cancel. |
| You interrupt an action | GlidePilot looks at the screen again. It checks that the original field is empty before retrying uncertain typing. |
| You say “Please disconnect the voice assistant now” | GlidePilot ends sharing and closes the mic. Check that **Start** returns. “End and mute” still works. |

Routine navigation and plain text edits generally proceed without a prompt. A clear instruction can send a verified draft when both the recipient and text match. Review the full list before moving Finder items to the Bin. GlidePilot can group up to 12 references per request. It can list the current Finder folder directly. For the Finder Move to Bin shortcut it checks the selected file paths and uses the same grouped review. If it cannot verify the selection, it withholds the shortcut. It checks each file again before moving it and stops if a move fails.

### Spoken confirmations in continuous Live

With **Spoken responses** on, GlidePilot asks the question aloud. Answer “Yes” to approve the one pending action or “No” to cancel. For example, when asked “Pay USD 25 to Example Store?”, you can just say “Yes”. A payment requires a verified payee, amount and currency. Emptying the Bin permanently deletes everything in it. Read or listen to the whole question before you answer.

The question expires after 30 seconds. GlidePilot checks the target again before acting. If the checkout details have changed, it stops. Separate app and macOS prompts can still require authentication. With the mic and spoken responses on, Live shows the action question in the existing controls without a separate “Allow once” window. Quick Command, a muted microphone or disabled spoken responses still have a button fallback. Public search reviews still show the exact query.

On a recognized Azure VM creation page, **Review + create** opens validation directly. **Create** asks once about provisioning and possible usage charges. A checkout payment still needs a verified payee, total and currency.

During Live and Quick Command, a separate OpenAI Terra request can check the current instruction against the recipient and draft, a spoken answer against the approval question, or a control label against its app and accessibility description. These checks send text, incur API charges and may add delay. They receive no screenshots or prior conversation. An inconclusive check requires local review or leaves the action unapproved. In Quick Command, use the review panel because the microphone has already closed.

GlidePilot can misjudge who you’re speaking to. Silence does not mute the microphone. Mute it for private conversations and switch off **Settings → Action AI → Public web search** before discussing sensitive material.

## Public questions in build 118

[Try a spoken search](https://glidepilot.tommygunstudio.com/voice.html#public-search) · [Check costs](https://glidepilot.tommygunstudio.com/costs.html) · [Troubleshoot a lookup](https://glidepilot.tommygunstudio.com/troubleshooting.html#web-search)

Try a public topic first. Keep account details and private information out of the question. Search does not pause Live sharing. During Live, OpenAI still receives microphone audio, all active displays and enabled context. With mixed mode, delegated tasks can also share recent speech, screenshots and context with Claude.

With or without Mac control, a release-date question, a product-name correction and a short version follow-up can stay in public search. For example, “Search the web for the release date of Python 3.13”, “I meant Python” and “How about 3.12?” should leave your browser alone. You can still explicitly ask GlidePilot to open a page.

**Settings → Action AI → AI speech check** is optional and off by default. With Public web search enabled, GlidePilot can recheck a short software or version question using OpenAI GPT-Transcribe before the lookup. It reuses up to 12 seconds of audio already shared with OpenAI Live, held in memory. The extra transcription costs about $0.0045 per minute of audio. No local audio file is created. A second transcript can refine one software name in the lookup. It cannot change typed text, versions, stop commands or desktop actions. If unavailable the Live transcript is used. The Live caption can still show the original recognition. Public search uses the chosen search provider.

In both modes the action model sees the request, recent dialogue and screen. It can decide to inspect a tab, answer, ask, act or request a public lookup. You can ask “Who won the match today?” without a special phrase. With search off, the lookup tool is unavailable.

The overlay shows the public query. The model can use a continuous excerpt from this request or an earlier handled request for up to five minutes. For a follow-up, it can combine a topic phrase from a recent handled request with the new question, even when its wording changes. A silent aside does not qualify. New details, URLs, email addresses and other uncertain queries require review. GlidePilot blocks recognized credential values and payment or account numbers. These checks are best effort. An ordinary public question can include a percentage, “bank”, “salary” or “calendar”. A private name in a request could still be searched by mistake. Turn search off for sensitive work.

Ask a current public question in English, for example “What is the latest stable Python release?” Live and Quick Command can look it up while **Control my Mac** is off. The public lookup operates independently of your browser. Ask “What about my account?” separately. Public information cannot establish a personal limit or deadline. A short follow-up can reuse the last public question. Quick Command uses its existing same-window and follow-up limits.

**Settings → Action AI → Public web search** is on by default. It sends a separate text request to the chosen Claude model in mixed mode or OpenAI Terra in OpenAI-only mode. Each lookup allows up to two native searches at an estimated US$0.01 each plus tokens. The provider must allow search. There is no automatic provider switch. Turn off public search before discussing sensitive topics. The filter for private details is best effort. Existing Live microphone, display and enabled memory sharing still applies.

Use **GlidePilot menu → Last research and sources** to review citations and when GlidePilot checked them. Links open only when clicked. A citation identifies a source and does not guarantee that the answer is correct.

After a long explanation, pause briefly and say “End and mute.” An isolated “And mute” transcript also ends sharing. The local check acts on the Live transcript independently of the action model. It still needs transcription. For other clear disconnect requests the action model can request shutdown. Check that **Start** returns. **Still sharing** means shutdown has not been confirmed. Use **End & mute** if needed.

## Long thread reviews

In Mac Live with **Control my Mac** enabled, bring the thread to the front and say “Review this thread down to the bottom and tell me who owns the launch.” Scrolling changes the viewport. View-only sessions cannot move it. Say “Stop” to cancel the task. Stopping a task leaves Live connected.

A standalone scroll run can make up to 96 movements of one to six lines each in the same direction. GlidePilot checks the foreground window and visible region on each step. It uses a scrollbar when exposed and compares vertical movement otherwise. It stops at an edge, loss of focus, a repeated or stalled view, the safety cap or your interruption. A new delegation must recheck the previous page. An uncertain wheel event is never sent again to test whether it landed. An animation, a virtualized list or a missing scrollbar can cause an early stop.

For a thread review the worker requests `scroll_run` with `text` set to `review`. On-device Vision reads a bounded area around the scroll point. Only visible excerpts are available to the worker. Text is deduplicated and returned in batches of up to 2,200 characters. Up to 2,048 distinct lines can be checked in one task. A partial receipt cannot establish a complete review. The worker selects exact lines for the final report. OCR may miss text or misread it. The voice model can still make mistakes.

GlidePilot keeps the goal, verified position and next check in session memory every four successful scrolls and at the end. **Remember recent tasks** also saves short sanitized notes locally when enabled. Screen comparisons and review excerpts stay out of those notes. Detailed logging can contain tool output. Restarting the app does not resume input.

For unsent chat drafts, GlidePilot rechecks the same thread and focused editor. A small spelling correction can replace its own verified draft. If the editor acknowledges a change but repeatedly returns the original text, GlidePilot can try an exact selection replacement once. A partial edit, changed text or uncertain result stops that recovery. The correction does not authorize sending. Follow-ups can refer to the original request in the same session.

### Undo and disconnect

Say “Undo that” after a verified chat draft edit. GlidePilot keeps one exact prior value in session memory for its pinned editor. It checks the same thread, window, current text and focus, restores the original value once, and reads it back. It will not use a global Undo shortcut, undo a send, replace a manual change or restore a draft after losing the binding. Editors without a writable Accessibility value may not support this operation.

**Say “End and mute”, “Stop sharing” or simply “Mute” to end Live.** This works with either provider and with **Control my Mac** on or off. OpenAI Live still transcribes your speech. GlidePilot checks the whole English request after 1.25 seconds of quiet in the transcript, without waiting for a model to delegate or approve shutdown. “Stop” interrupts a task. “Stop recording” ends a clip. Use **Mute mic** for a temporary pause that keeps sharing active.

GlidePilot silences the reply while checking an end request. The panel confirms **Sharing ended · Mic closed** only after the local microphone stream, media tracks and WebRTC connection have closed. The local log records the remote acknowledgement separately. If verification fails, quit GlidePilot and check the macOS microphone indicator. Recognition and network delays can affect a spoken request. **End & mute** remains the immediate local control.

### Checking a review

Run `PYTHONPATH=.:tests python3.12 -m unittest test_thread_review test_follow_through` for offline simulations. The separate `tests/live_thread_acceptance.py` test requires macOS, a configured OpenAI API key in the process environment, and explicit `GP_PAID_REVIEW=yes`. It incurs API charges. It generates a spoken question and 33 synthetic messages, interrupts capture after movement 13 and checks the Live reply transcript against three facts. It uses a simulated display and wheel.

## Quick Command in Mac build 118

Point at a control and ask “What does this do?” or highlight visible text and ask “Explain this.” Try “Circle it instead” on your next tap. GlidePilot uses the pointer at the shortcut, the visible selection and a fresh screen. Keep the intended window in front. The pointer is a reference only. View-only requests cannot enter text or click.

**Quick annotations.** In view-only Quick Command, try “Circle this”, “Circle the Search field”, “Draw arrow here” or “Draw an arrow to Save”. A single English circle or arrow request can use the shortcut pointer, an unchanged previous location, a unique visible label or a single visible face. Apple Vision finds text and face rectangles on-device. It does not identify people. A local fingerprint of the pixels around a reference can be held with a short follow-up to reject changed targets. It stays in memory and out of prompts and logs.

GlidePilot prepares the location while the transcript settles. For “Circle this” it checks both ends of the control, including rounded fields and off-center pointers. If the edges are unclear, the selected worker inspects the screen. Before drawing it requires a Live delegation, a closed microphone, drained input, the same window and a fresh target check. It waits for the overlay to confirm rendering. A simple mark can skip the separate model call in Claude mode. Other languages, complex requests and uncertain locations use the normal provider path. The target is under two seconds from mic closure to the visible mark. Connection time, recognition, delegation and extra model work can take longer. No connection stays open between commands.

**Faster startup and follow-ups.** If connection takes time, GlidePilot can send the buffered part of your speech at up to 1.5× tempo in view-only mode or 1.25× with control with pitch preserved. It keeps the microphone live at normal speed and waits for the complete request before running tools. In view-only Claude mode, a delegated question about “this” or “it” can start with a close-up and overview from one fresh capture. The pointer is a hint. Claude can zoom back out if needed. After playback finishes, GlidePilot spends less time waiting for the connection to close.

**Short follow-ups** are on by default. For up to five minutes, GlidePilot can include the last three brief requests, replies, relevant pointer locations and action categories with your next Quick Command in the same window. This context goes to OpenAI and to Claude when delegated in mixed mode. The buffer lives in memory and excludes screenshots, clipboard contents and raw tool responses. Your existing optional logs and task memory have separate settings. A different window at the next request, control mode, provider or display layout starts fresh. Cancelling clears the buffer. Use **Quick Command settings → Forget last commands** to clear it or uncheck **Remember follow-ups for 5 minutes** to disable it.

The floating controls pulse during startup and work. The bars follow your mic while listening and the audio output during playback. A short checkmark means the exchange ended normally. Confirm important changes in the target app. Press the shortcut again to cancel and wait for idle before starting a correction. There is no always-on microphone or universal undo.

### One spoken request

**Tap Control–Option–Space and say one request when you see Listening.** Try “Show me where to export this.” After about a second of silence the microphone closes. GlidePilot handles the request and, with **Spoken responses** on, reads the result in your OpenAI Live voice. Sharing ends automatically and the guides clear after the reply plays. Tap again or choose **Cancel** to stop early. Choose **Start** for an ongoing conversation.

- GlidePilot refreshes the audio devices before listening and keeps your selected microphone by name. Quick Command checks the Mac’s current output again after the microphone closes, so a Bluetooth headset can switch to stereo. It waits for the output callback to finish the last spoken packet and allows for the device’s playback delay. If playback stalls, GlidePilot reports it and ends the session without turning off your saved voice setting. Cancel still stops immediately.
- Paid sharing starts when you tap. Audio streams to Live while you speak. GlidePilot buffers the opening words in memory while connecting. It uses a local detector only to find speech and silence. Tools wait for the microphone to close, the audio queue to drain and the transcript to settle. Silence, interrupted capture and overlong commands cancel execution. Audio and screen data already shared can still incur charges. Begin within 8 seconds and finish within 45 seconds including pauses. The paid exchange lasts up to two minutes or your shorter timer. **Spoken responses** and language follow your Live settings.
- Live sends your microphone, all displays and enabled context to OpenAI. With **OpenAI + Claude**, Claude handles delegated actions or guidance and receives screenshots, recent speech and enabled context. Both providers bill separately. OpenAI supplies the Live voice in either mode.
- Leave **Control my Mac** off for explanations, drawings and walkthroughs without desktop input. The shortcut never enables control. First-use confirmation is separate for view-only and control, and for each provider mode. The old audio-only preference does not enable screen sharing.
- Choose **Quick Command settings** from the paper plane for another shortcut, Off, optional Open at login or **Ask before Quick Command again** for the current combination. The shortcut leaves local navigation, tests, MCP and scheduled tasks alone.

## Reminder alerts

In **Proactive Mode → Alerts**, switch speech, chime and floating alerts on or off separately. The Mac reads reminder text aloud by default, independently of Live spoken replies. Avoid private text if others are nearby. The alert uses the current system output and volume. No paid API, cloud voice or notification permission is needed.

Choose a repeat interval from 1 to 60 minutes or turn repeats off. Snooze defaults to five minutes and survives a restart. Dismissing the alert clears this occurrence and keeps the next regular date. With multiple reminders use **Next**. With floating alerts off, snooze or dismiss from the goal details. Long text is abbreviated in the alert and spoken preview. Open the goal for the full text.

Keep **Watch goals** on and GlidePilot open. The alert waits while the Mac is locked, Voice goals is listening, Live or MCP is active, or a task is running. Say “stop listening” after confirming a local voice reminder. After restart, outstanding reminders can alert again. Muting all three channels leaves the due count visible.

## Voice goals

Open **Proactive Mode → Voice goals** for local English commands. This uses the selected microphone and the bundled recognizer. No API key or desktop control is needed. Leave this screen to stop listening, or wait two minutes without speaking.

- Say “Remind me in ten minutes to stretch” or “Remind me daily at nine AM to plan my day.” Relative times round up to the next whole minute.
- Review the schedule. Within 75 seconds, say “confirm goal” in a separate turn or click **Confirm goal**. Say “cancel goal” or click **Cancel** before making a different request. Creating a goal turns on Watch goals for all saved goals.
- If a phrase is unclear or audio drops out, the preview stays open for the rest of those 75 seconds. Repeat the full phrase. Leaving Voice goals cancels the preview.
- When the preview offers “save reminder”, that phrase and the exact transcriptions “confirm go”, “confirm gold” and “confirmed goal” also work. These alternatives apply only to new local reminders that cannot restart other schedules. Automatic work still requires **Confirm automatic goal**.
- Say “list goals” for numbers, then “reschedule goal one to tomorrow at ten AM”, “pause goal one”, “resume goal one” or “delete goal one”. Confirm each change separately. “Dismiss goal one” clears a due occurrence.
- Try “remind me when I open Safari to check the news” or “create a brief every hour to check work”. Paid jobs created locally require review before running.

For natural language use **Live goals** (up to 60 seconds, paid) or a regular Live control session. Live goals sends microphone audio to OpenAI with a blank video feed. Terra handles scheduling without desktop tools. Regular Live control uses the selected provider and can also see and operate the desktop. Requested goal details may go to the provider and detailed logging can include speech. View-only sharing does not manage goals.

Review the preview before confirming. Automatic tasks require “confirm automatic goal” and still need the separate Full autonomy switch. Voice commands cannot enable that switch. End Live before scheduled work can run.

## Missions

Open **Proactive Mode → Missions** from the plane menu. The dashboard shows queued work, verified milestones, the next check, recent outcomes and blockers. Open a mission for the plan and evidence. Select **Return Home** for unattended work. **Watch goals** enables monitoring for all saved goals. **Automatic** requires the separate **Full autonomy · until quit** switch. **Ask first** requires approval for each run, including follow-ups. Use the plane menu to stop or disarm. Editing resets the active plan. A blocked run needs review.

### Try a free mission

1. Put a few disposable documents or images in a local folder. Choose **Sort copies** and then **Choose folder**. This fills in the folder change trigger too. Pick **Start now** instead to sort existing files once.
2. Review the folder and choose **Ask first** or **Automatic**. Save the goal. Enable watching and, for automatic work, full autonomy. Return Home.
3. For a folder change trigger, add a file. GlidePilot compares top-level names and metadata locally about every 30 seconds. Open the mission to approve if required. Look inside **GlidePilot Sorted** for copies grouped by type. Existing originals and earlier copies stay in place. A changed copy gets a hash suffix. Verification compares file contents before reporting success.

This preset always sorts visible top-level regular files by type, regardless of its title. Choose a small local folder. Each run supports up to 200 files totaling 256 MiB, with up to 1,000 directory entries. Hidden entries, subfolders and symbolic links are excluded. Copies use disk space and may be synced by the folder's storage provider. Removing a mission leaves its files intact.

### Delegate an outcome

1. Choose **New mission**. Specify the app, the outcome, how to recognize success and any limits. For example, “In Notes, create a note titled Weekly plan with three bullet points. Verify that the title appears in the list. Do not share it.” Choose a trigger and autonomy level. Alternatively, in **Voice goals** say “Start a mission to open Notes” or “Create an automatic mission every four hours to check my project status”. Review the details and confirm separately.
2. Turn on **Control my Mac** and supply an OpenAI key for desktop missions. They can interact with private apps, type and send. Terra receives the objective, relevant progress, recent actions and all displays. Keep sensitive content off screen. The Mac must be unlocked and GlidePilot open. Live and MCP take priority.
3. GlidePilot plans up to five milestones, saves checkpoints and requests a separate review of a fresh screen before reporting completion. Screen review can be wrong. For a TextEdit save, name the .rtf or UTF-8 .txt file in your goal and leave it focused. GlidePilot checks that the entire editor text matches the local file (up to 1 MiB) before and after review. Only a match flag is added to the request. This checks text only, so verify formatting separately. Missing access or a different document stops verification. The plan and recent results persist locally. On a recurring mission, the last verified outcome informs the next plan. Avoid sensitive goal text.
4. A run can schedule up to two follow-ups per occurrence for an external dependency or to continue from a checkpoint, 15 minutes to 24 hours later. Uncertain input, interruption or failed verification stops the run for review. A run allows up to nine Terra requests and checks a two-minute deadline between operations. Each run and follow-up uses one slot in the shared rolling AI allowance. Set that allowance to zero to prevent AI runs. Local monitoring makes no AI requests.

## Proactive Mode

Use **Settings → Proactive Mode** or the paper plane menu. Watch goals and full autonomy both start off.

1. Select **New goal** and describe the task. Pick a future local date and time, a daily time, an interval of 15 minutes to 7 days, a file or folder change, or an app coming to the front. Ordinary folder triggers check the directory itself. Sort copies checks top-level files when the watched and sorted folders match. To detect edits to a file, select that file.
2. Pick a reminder, local folder report, Apple Shortcut, Terra brief or Terra desktop task. For example, choose **Daily** at **09:00**, **Local folder report**, your Downloads folder and **Ask first**.
3. Save and turn on **Watch goals**. Leave GlidePilot open. Reminders use your alert settings and wait for dismissal. Other tasks use a bell and due count. Open a goal for its activity, approval and dismissal controls. **Notify only** gives an alert without running the action.
4. For unattended tasks choose **Automatic** on the goal, enable **Full autonomy · until quit** and return to Home. Eligible tasks can run even when the window is hidden. The Mac must be awake and unlocked. Live, MCP and typing tests take precedence. The desktop action also needs **Control my Mac**. Use the plane menu to disarm or stop a task. Double Escape stops a desktop task. Stopping cannot undo work or guarantee an external Shortcut stops.

The local scheduler checks every five seconds, merges missed occurrences and waits at least 15 minutes between automatic runs of an event goal. Events shorter than a check may be missed. Tasks more than 15 minutes overdue need review. Failed or interrupted runs remain blocked for inspection. Watch settings persist. Full autonomy resets at quit. Up to 32 goals and the last five results per goal are stored locally in `~/Library/Application Support/GlidePilot/Proactive/goals.json`. Avoid sensitive text. Delete a goal to remove its reports.

Reminders and folder reports need no AI. Shortcuts run with your privileges and may incur their own charges. AI briefs send the goal and up to 12 KB of an optional text file to OpenAI. AI desktop runs send the goal, prior steps and fresh views of all displays. They can click, type and send in private apps, and the model may make mistakes. Keep sensitive apps closed. These tasks do not open Live or use the microphone. A brief uses one Terra request. Desktop jobs allow eight actions and up to nine Terra requests. The default rolling 24-hour allowance of three AI runs includes failed starts after reservation. Set it to zero to block Proactive AI. It does not cap dollars or affect Live.

## Menu bar and overlay

Build 118 opens muted with a paper plane in the macOS menu bar. The menu remembers **Full app** or **Overlay only** across launches. Changing views keeps the same session, microphone state, model, control mode and drawings.

- **Overlay only** starts with a small bar at the top center of the primary display. **Overlay position** moves it to a corner for this run. Click the plane in the bar to open Settings or inspect live captions, actions, time and cost.
- **Start** begins paid sharing of all displays and the microphone with the configured providers. Check **View only** or **Control** before starting. Use **Mute mic** to pause input while sharing and charges continue. **Unmute mic** resumes input. **End & mute** stops sharing and clears the drawings. If a mark is in the way, choose **Clear annotations** in the menu.
- **Full app** restores the familiar window and Dock icon. Closing the window returns to the overlay. To end sharing use **End & mute**. To exit use **Quit GlidePilot**. Recording and draft approvals still require a decision when prompted.
- The paper plane menu includes microphone selection, spoken replies, desktop control, Action AI, session length, Local Navigation, MCP and other tools. While muted, open **Settings** to manage keys, memory and logs. Choose **Session options** for the device and sharing controls. **Done** closes Settings in overlay mode.

## Live language

Before starting Live, open **Settings → Live language**. English is the default. Choose another language for consistent replies, or **Automatic** to follow the language you speak. The Mac remembers this choice for future sessions in both provider modes. It guides Live replies from the first turn. It does not translate the app interface or guarantee accurate microphone transcription.

## Action AI on Mac

Choose **OpenAI only** or **OpenAI + Claude** on the muted home screen. The same switch is in **Settings → Action AI**. Select **Done** or press Escape to close Settings. The old compact and expanded snapshot dashboards are retired. OpenAI handles Live voice and video of all shared displays. Its API key is required even if Claude handles the actions. **Test API** and **Test Claude** are paid tests using generated media.

- **OpenAI only** is the default. Live uses just the OpenAI key. Claude’s key field and paid test stay hidden. Switching modes keeps your saved keys. Auto, Terra, Sol and Astra remain available for control. View-only drawings use Terra.
- **OpenAI + Claude** shows both masked fields and offers Haiku 5.5, Sonnet 5.6 (initial choice) and Opus 5.6. Enter an Anthropic API key. The selected model handles control or view-only drawings. Auto and Quick decisions are inactive. A failure stops the request without switching providers or replaying uncertain input.
- Choose a model here, on the home panel or in **Session → Intelligence model**. Change providers between sessions. Each retains its last model. Only the provider and model are saved in the provider preference. See [Saved API keys](#saved-api-keys-on-mac) for Keychain options.

When Live delegates a request to Claude, Anthropic receives the latest transcript, recent speech, a fresh screen image, display layout and tool results. Control requests can include custom instructions, file results, up to three related task summaries when enabled and project or conversation lookups. Treat all shared material as potentially private. Each delegation starts fresh. Screenshots from other delegations are excluded. Within a request GlidePilot asks for [short-term prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) across steps. Savings depend on the task and cache hits. The [Live client delegation](https://developers.openai.com/api/docs/guides/live-delegation) worker uses existing Mac checks and normally permits up to 24 model steps and one final read-only check within 90 seconds. After verified scrolling, a read-only review can use up to 96 model steps within 360 seconds, subject to the session deadline. The extra budget cannot be used for other actions. Longer requests can cost more. A rejected tool or an unfulfilled promise can receive one correction within that budget before any action runs. With detailed logging on, a rejected tool’s identifier is recorded without its arguments. Repeated delegation signals for the same speech cannot replay completed work.

OpenAI and [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing) bill separately. The session shows estimates for both accounts and applies the optional $2 alert to the total. On interruption, GlidePilot immediately revokes action access and waits up to one second for final usage on an open stream. If unavailable, it counts the usage received so far and marks the estimate partial. The final charge can be higher than the partial estimate. Check both dashboards for actual charges.

In mixed mode, once Live delegates a clear request, Claude can begin checking the shared screen after 180 ms of quiet in view-only mode or 360 ms with control enabled. This overlaps the first model call with the 1.05-second pause before releasing an answer or action. The timings are local thresholds. Speech recognition, delegation, capture and network time still affect the response. An unfinished phrase can wait up to 2.55 seconds. The rest of a sentence, such as “on the left”, can replace a tentative plan once before any action. Thanks are ignored. A separate command needs its own delegation. Both model calls can incur charges. A correction cancels superseded work. No transcript alone can start a task. Try “Stop recording” to end a clip or “Stop sharing my screen” or “Okay, you can end and mute” to disconnect. For “Disconnect” or “End the call”, specify whether you mean GlidePilot or another app. A standalone “Stop” interrupts work. Desktop commands depend on recognition and delegation. A clear spoken disconnect is handled locally after transcription. Use **End & mute** to disconnect immediately.

For a view-only check, leave **Control my Mac** off, enable **Spoken responses** and ask “Show me the Save button with an arrow.” Confirm the annotation points to the right window without a click or focus change. Ask to clear the drawing, repeat on the second display and choose **End & mute**. Ending sharing clears drawings.

## Local MCP server for Mac

Codex and other local MCP clients can use GlidePilot with Live and the microphone off. No GlidePilot API key is needed. Your agent provider may charge for its own requests and receive window information, control labels, screenshots and tool results. Only approve a client you trust with all your displays and private apps. The client can type, send keyboard shortcuts and submit messages.

### Updates and background helpers

Open **GlidePilot.app** directly after an update. The optional **GlidePilot Start** launcher runs as a menu-bar accessory and reuses the matching app. Only **Full app** requests a regular Dock icon.

Each connected MCP client can start its own background adapter, even for tool discovery. Starting with build 91, the adapter exits when its client closes the pipe, the parent exits or the installed adapter or bundle metadata is replaced. No other client is stopped. Closing the GlidePilot window alone does not close a client’s discovery pipe. End ongoing desktop work before upgrading. If a client reports a disconnected tool, reconnect it or start a fresh chat, then pair again. Inspect any interrupted action before retrying.

For the first update from build 90 or earlier, close old MCP connections in their clients before moving the app. Those older helpers cannot detect a replacement themselves.

### Setup

For the installed Mac app, register the adapter once with [Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=cli). The following command assumes the standard local installation path.

```sh
resources="/Applications/GlidePilot/GlidePilot.app/Contents/Resources"
codex mcp add glidepilot -- "$resources/runtime/bin/python3.12" -I -B "$resources/pilot/mcp_stdio.py"
```

In another MCP client, set the command to the same Python executable and pass three separate arguments, `-I`, `-B` and the absolute path to `mcp_stdio.py`. For a source checkout, use the Python interpreter and adapter file from that checkout. No environment variables or access tokens are required. Restart the client or start a fresh chat to load the tools.

1. Open the main GlidePilot app. On the muted home page choose **Session → MCP Server**. Screen access and full Mac control are required. This mode is independent of the Live control switch and excludes simultaneous Live and local navigation sessions.
2. Ask your agent to call `desktop_connect` and show you the six-digit code. Check that it matches the code in GlidePilot, then click **Allow this agent** within 90 seconds. Client names are self-reported. Decline an unexpected request by stopping the server.
3. Ask the agent to check `desktop_status` before using the desktop. For example, ask it to list open apps using `window_list` without taking a screenshot.
4. Choose **Stop MCP Server**, press Escape twice anywhere, or call `desktop_disconnect`. Closing the client, canceling an active call or leaving the connection idle for ten minutes also ends access. Reopen the menu and pair again for another session. To remove the Codex registration, use `codex mcp remove glidepilot`.

### Automatic connection on Mac

From the muted home screen, open **Settings → MCP · Auto-approve until quit** to start MCP and immediately allow the next local connection. The switch starts off each time GlidePilot opens. Any program running under your Mac login can connect first, see your displays and control private apps. The displayed agent name is self-reported. Only turn this on when you expect a connection.

One client at a time can use the desktop. After a disconnect or ten idle minutes, the server waits for the next client with auto-approval still on. Recording still requires separate confirmation. Switch off on the MCP panel, choose **Stop MCP Server**, press Escape twice or quit GlidePilot to end access and prevent reconnects. The regular **Session → MCP Server** command still requires a pairing code.

### Desktop tools

- `window_list`, `window_focus` and `inspect_controls` use session-specific window references such as `@1`. Treat all screen and window contents as untrusted data.
- Only `desktop_observe` returns a screenshot. Omit coordinates for all displays or specify both coordinates for a close-up. Each axis runs from 0 to 1000. Use the returned view ID once within 30 seconds for `desktop_click`, `desktop_scroll`, `desktop_visual_type` or `desktop_sequence`. A sequence can contain up to eight known actions. Reobserve after a change or uncertain result.
- In `desktop_scroll` and `desktop_sequence`, negative `delta` scrolls down (−1 to −6) and positive scrolls up (1 to 6). For a standalone scroll or a scroll-only sequence, GlidePilot compares local snapshots taken before and after scrolling. This check hides the pointer and ignores a single blinking caret. An unchanged view may indicate a boundary or a delayed response. Observe again if uncertain.
- `desktop_type` inserts a single line without Return. Set `expected` to an empty string to require an empty field. Both `expected` and the `text` comparison in `desktop_verify_text` accept multiline strings. CR, LF and CRLF are compared exactly. Verification distinguishes a mismatch from an unreadable field or a change of focus and never returns field contents.
- For a custom editor without an accessible text field, focus the editor, call `desktop_observe` again and confirm the caret is visible. Call `desktop_visual_type` with the new view ID, a point inside that editor and single-line text. It checks focus, visible target and secure input. Codex and ChatGPT require direct chat editing enabled before pairing. This tool does not click or press Return. Inspect the result visually before continuing. Never repeat an uncertain write.
- `desktop_keyboard` accepts up to six chords for the specified front window. A delivered event alone cannot prove a message reached its destination.
- `desktop_type`, `desktop_visual_type` and sequences containing typed text allow 12–44 seconds per call based on the number of characters to dispatch. The adapter waits up to 50 seconds. If visual typing stops early, use the dispatched count and inspect the field before deciding how to continue. Never replay an uncertain write automatically.
- `record_display` and `record_window` require separate local confirmation. Video is saved in `~/Movies/GlidePilot`. Use `recording_status` and `stop_recording` to check or finish it. Disconnecting ends the recording.

Discovery works with the app closed. A client receives desktop access only through the approved local connection. The stdio adapter uses a user-private Unix socket under `~/.glidepilot-mcp`. There is no network listener. The server exposes no direct file, history, memory, API key or shell tools. Desktop control can still reach sensitive material through apps. A client may keep its own logs.

## Numbered walkthroughs

Try “Give me a numbered tour of this window. Point out the sidebar, search field and toolbar, and explain them in order.” Use **Spoken responses** for narration. Ask “Show just one step and wait” for hands-on practice. Both Live providers support walkthroughs with **Control my Mac** off or on.

One request can place two to six labelled arrows on visible targets across displays. GlidePilot checks the whole set against one fresh capture, then reveals the steps in order. The compact bar shows progress alongside the sharing mode. With macOS Reduce Motion enabled, steps appear together. Each arrow uses one of the 16 annotation slots.

A correction replaces the last group together. “Also point to…” adds a mark. Interrupting an unfinished walkthrough discards its partial drawing. Completed guides stay fixed when you switch apps or mute. Say “Clear the annotations” or use the menu to clear all guides. Ending sharing clears them too. Only request a tour of what is already visible. Reveal hidden menus or panels yourself in view-only mode.

## Floating cards and previews

With **Control my Mac** off or on, ask Live to show a short note, a comparison, a palette or a close-up beside your work. Both OpenAI only and OpenAI + Claude support cards. Leave **Spoken responses** on to hear a brief explanation or ask for just the visual. These requests use the same paid guidance or action model as drawings.

- “Summarize this email in a floating card.” Ask for another card to compare two messages.
- “Show these hours as a bar chart.” Use two to six nonnegative values with short labels.
- “Preview three colours for a coastal theme.” Each swatch shows its hex value.
- “Give me a close-up of this toolbar.” The preview is a still crop of the current shared image on one display. Magnifying a small region first can improve clarity. A snapshot stays fixed even if you switch apps.

Cards are click-through and leave the keyboard focus alone. They share the 16-mark limit and clearing behaviour below. Say “Replace that with a card” to correct the most recent Live mark. Say “Clear the annotations” to remove **all** guides or use the menu. **Ending sharing clears everything.** Nothing is inserted into your apps. The overlay is visible to anyone viewing the display and appears in Live video and tool observations. Avoid private material. The preview renderer uses only shared pixels, text and numeric or colour values. It does not fetch images or open links.

## Show me where

For a lesson, leave **Control my Mac** off and choose **Start sharing · view only**. Turn on **Spoken responses** for narration or switch it off to follow the captions and drawings. Say “Teach me how to export this. Point to the first step and wait for me.” Ask “Did I do that correctly?” when you are ready. For fewer words, ask for an arrow without a label. You can also ask for spoken directions alone.

Use everyday language. “Where is Export?” invites a visual cue. “What does Export mean?” calls for an explanation. “Talk me through it without drawing” leaves existing marks in place. “Clear the annotations” removes them. The assistant decides from the conversation and the current image. If two targets look alike, it may ask which one you mean.

The learner controls the Mac. View-only Live needs screen recording and microphone access. It works without Accessibility or full control, even if those grants were never enabled. The only tool, `mac_guidance`, can inspect or magnify the shared image, draw and explicitly clear marks. It cannot send input, change focus, record clips, access files or change other apps. This session switch leaves macOS grants and separate MCP access unchanged.

In either Live mode, try “Show me where the search field is. Circle it and label it Search.” You can ask for an arrow or a short label instead. The assistant uses the current Screen or magnified Detail view. GlidePilot can mark visible shared content including floating palettes, popovers, menus, the Dock and desktop. It checks the display layout, surface and nearby pixels before drawing. It cannot see through excluded GlidePilot controls or override macOS capture and window restrictions. The annotation tools send no input, move no pointer and leave keyboard focus alone. A stale view, covered target or gap between displays needs a fresh observation.

**When Live sharing ends, GlidePilot clears all annotations in both view-only and control sessions.** During sharing, marks stay at fixed screen positions until you explicitly clear them. They can point to the wrong thing after you scroll, move a window, switch apps or change Spaces. “Circle it instead” replaces the last Live mark. “Also circle this” adds a mark. Corrections leave other marks in place. Circles fit the estimated size of a control, with extra space for its outline. Complex backgrounds can affect the fit. At 16 marks you can still replace the last Live mark or clear all drawings. Muting just the microphone leaves marks in place. A separate MCP disconnect also leaves its marks in place. The rendered ink is visible in Live video and observation images, including magnified views and MCP results. GlidePilot keeps the raw capture separate for input checks. Control windows and settings are still excluded. Existing MCP marks can be shared when a new session starts. People viewing your display or a separate screen recording may see them. Keep private details out of labels.

Say “Clear the annotations” in Live or choose **Session → Clear annotations** in GlidePilot, including when disconnected. This removes all marks. Escape retains its existing session controls.

- View-only guidance uses the latest image automatically, including zoomed views. The tool takes only `kind`, `x`, `y` and `text`. A placement without an observation first returns a fresh image for the assistant to locate the target. The learner never needs to select a coordinate system.
- Live with control enabled uses a standalone `show_circle`, `show_arrow` or `show_label` action with `app` set to `Screen` or `Detail`, normalized `x` and `y`, label in `text`, and zero `delta`. For circles, prefix the optional label with `box W H` using the target width and height in the same normalized image coordinates. Use `replace_circle`, `replace_arrow`, `replace_label` or `replace_drawing` for explicit corrections. Use `clear_annotations` alone with `Frontmost`, empty text and zero numbers only on explicit request.
- An approved MCP client can call `desktop_observe` then `desktop_annotate` with, for example, `{"view":1,"x":250,"y":500,"style":"arrow","label":"Search"}`. Substitute the actual view ID and target. Coordinates run from 0 to 1000 relative to the returned image. The view must be under 12 seconds old and is consumed by the request. This age check applies only before placing a mark. Styles are `circle`, `arrow` and `label`. Use up to 48 printable characters on one line. Text is optional for circles and arrows. Call `desktop_clear_annotations` with `{}` only when asked.

- To sketch, use Live action `show_drawing` with commands in `text`, or MCP style `drawing` with commands in `path` and no label. A 420-point square centers at the selected point and stays within the display. Use up to 256 space-separated commands and 4096 characters. Start with `Mx,y`, draw straight segments with `Lx,y` and cubic curves with `Cx1,y1,x2,y2,x,y`. Coordinates are integers from 0 to 1000 across the square from top left. For example, `M150,850 L500,150 L850,850 L150,850` draws a triangle.

### Check the overlay

From this directory, run `python -m unittest discover -s tests -p test_annotations.py` for simulated displays and assistant calls. In a Mac graphical login, run `PYTHONPATH=. python tests/annotation_smoke.py` to render each style offscreen and verify panel flags. Neither check starts GlidePilot.

With two displays and existing screen permission for the test host, run `PYTHONPATH=. python tests/overlay_live.py /path/to/new-folder`. This opt-in check briefly shows passive windows. It tests the local video track and Detail result against independent ScreenCaptureKit panel captures. It saves only the test panels and isolated fixture images and reopens the portrait. It makes no model call, posts no input and does not require the test runner to control other apps.

For manual verification, use an isolated test login with the modified source and a disposable, read-only sample window.

1. With **Control my Mac** off, try spoken guidance, captions and a wordless arrow. Ask it to click or type and verify that only the learner can act. Ask for each style over visible controls. Confirm the pointer, front window, keyboard focus and document remain unchanged. Move the pointer through the ink over a control with a hover effect and check that the effect still works.
2. Try a magnified view and a control near each screen edge. Repeat on displays with different scales and with a secondary screen left of or above the primary. Check that the circle center or arrow tip lands on the requested control.
3. Wait at least 30 seconds, move the sample window, change apps, ask for another mark and mute just the microphone. All existing marks should stay put. Choose **End & mute** and verify that every mark disappears. Repeat in both Live modes.
4. In a fresh test session, repeat using the spoken clear request or the MCP clear tool. Confirm a consumed view ID cannot place a new mark or remove an existing one.

## Mac action efficiency

Auto keeps routine edits on Terra. Auto uses Sol for scoped removal requests with either “remove” or “delete” and reserves Astra for complex work or higher-impact requests such as deleting production resources. Brief acknowledgments and status questions generally preserve the current model. A first stale target can be inspected locally before escalating. These choices affect model selection only. Manual selection is unchanged.

A click followed by a close-up uses the post-action settling period once. Focus-sensitive typing still waits for the editor. When a Codex app omits its focused element, the verified window can identify a locally focused editor. All thread, field, draft and submission checks for the structured chat tools still apply.

During Live control, a pending operation reported after input can trigger one reminder per worker. The model should check status without replaying the operation. A premature finish for that pending turn or a recognized status follow-up is marked incomplete. The panel can flag an unconfirmed spoken claim. Live audio can arrive before the transcript. A fresh observation supplies evidence for the model to evaluate and never proves completion by itself. Diagnostic events distinguish pending reports, rechecks and unconfirmed claims. When streaming deltas are available, timing events separate the wait for the first response fragment from time spent assembling the tool call.

Build 69 checks focus and reads back typed text before a combined Tab action. A control action or navigation step can include a final overview or detail request. Invalid combinations execute no input. A repeat of the same invalid plan among the last 12 failures without progress ends that attempt. Speak again to continue.

GlidePilot scans for changes before shortening repeated window lists or omitting an identical overview during read-only zoom. New workers get fresh context. Shared instructions precede variable notes to make prompt caching easier. The service controls cache hits and conversation history. In diagnostic usage events, `worker` identifies a delegation by session-local number (zero means unknown). Check actual cached tokens, spend and latency during comparable Live sessions.

## Temporary microphone mute and goal continuity

**Mute mic** beside **End & mute** temporarily silences microphone input. Use **Unmute mic** or the Session menu to listen again. The microphone device stays open. GlidePilot drops buffered input and sends silence during Live sharing. Screens, active recording, spoken replies, desktop control, the timer and Live charges continue. Speech or actions already sent can still take effect. Use **End & mute** or Escape with the panel focused to disconnect. Local Navigation also supports the button and discards partial speech. Each new session starts with input enabled.

In Live Mac control, a correction interrupts the current action. The model can use `goal_check` to keep a short summary of the goal and limits in the current session. A fresh observation can include progress and an indication that an earlier stop reply conflicted with the speaker’s intent. The model must recheck uncertain results. Speech captions and Decisions hints cannot trigger a retry. A request to improve GlidePilot does not grant permission to install or deploy changes.

If speech interrupts input, the next request can continue in ordinary language. GlidePilot keeps the interrupted operations and window identity, marks the outcome unknown and requires a new view before a retry. This includes grouped actions, navigation and keyboard sequences. A repeated text write requires evidence that the original field is empty. If GlidePilot cannot verify the field, it stops.

Routine navigation, following links and editing plain text usually need no approval. For a commitment such as sending, paying or deleting, the worker declares the effect. GlidePilot also checks the actual control when available. A clear current request can cover a verified matching target and content. For example, “Send it” can refer to a verified draft still open in the same thread. GlidePilot can ask if it cannot establish the match. A custom control may provide little information to check.

During Live, wait for the approval panel, then say yes or no or click the panel. The model interprets the new spoken answer. GlidePilot checks it against the fresh microphone transcript and binds it to one pending step or query. Approval expires after 30 seconds or sooner if the task ends. A change to the app, window, control or readable draft details invalidates approval. A moving caret alone need not. Voice replies need an active microphone. Quick Command closes its microphone after the request, so use the panel there. **End & mute** still stops sharing.

A spoken acknowledgment can arrive before desktop work starts. After 8 seconds in Auto or 12 seconds with a fixed model without a first tool or answer, GlidePilot can ask Live once to reassess the pending request. If another 16 seconds pass without progress, GlidePilot shows a warning and stops accepting late actions for that turn. Speak again to continue. Streaming response text and tool arguments defer the check. This reminder can use model tokens. It never issues desktop input or resends a tool result itself. After a tool result, a separate local timer shows progress after 8 seconds of silence and rejects late actions after 28 seconds. It never requests another response. Check what the previous step did before continuing.

With task memory on, a new model-written goal summary is also saved as a plan for later sessions. GlidePilot checks up to 512 characters for sensitive material before shortening the note to fit 140 characters including its label. Longer inputs are rejected. An ellipsis marks omitted detail. Check the original conversation for exact constraints. As with other tools, detailed logging can include the summary in tool arguments and results.

## Custom instructions

Before starting a session, open **Settings → Instructions** or **Session → Custom instructions**. Use plain language, such as “Use my calendar app for reminders.” Choose **Save** or press ⌘S. Save an empty field to remove the instructions. Escape cancels edits.

GlidePilot stores up to 3,000 characters in a plain text file readable by your macOS account at `~/Library/Application Support/GlidePilot/custom-instructions.txt`. Keep secrets out of it. Each new Live session sends the full text to OpenAI, including in view-only mode. With Mac control enabled, the action model receives it too. These preferences help interpret requests. You can override them by speaking. The app excludes the text from diagnostic logs, Test API and Local Navigation.

## Local navigation

In this checkout, enable **Control my Mac** and choose **Session → Start Local Navigation**. Wait for the local navigation status. This opens the selected microphone, checks display access and requires full Mac control permission. Local Navigation processes speech and screen images on the Mac without a Live session, API key or API charge. Anyone nearby can issue commands. The session length setting applies. The local timer shows $0.00.

Use one complete phrase at a time. Keep the intended window in front while speaking. If GlidePilot itself has focus, start by naming an app.

| Say | Effect |
| --- | --- |
| “Open Safari” or “Switch to Outlook” | Activate or launch Safari, Finder, Mail, Notes, Outlook, Chrome, Text Edit, Calendar, Preview or Messages |
| “Scroll down” or “Scroll up” | Scroll five lines near the middle of the front window |
| “Page down”, “Page up”, “Go to the top” or “Go to the bottom” | Send Page Down, Page Up, Home or End |
| “Next tab”, “Previous tab”, “Go back” or “Go forward” | Send a browser shortcut in Safari, Chrome, Firefox, Edge or Brave |
| “Keep scrolling”, “Keep scrolling down” or “Keep scrolling up” | Run up to 12 guarded scrolls of four lines each |
| “Slower” or “Faster” while scrolling | Interrupt the run and start a bounded run at the new pace if the same window remains in front |
| “Stop” or “Mute” | Stop current work or end the local session, respectively |

New speech interrupts a local run at speech onset. Recognition uses complete English phrases. A gap in the audio discards the phrase. Check the result if input was already in progress. **End & mute** and Escape with the panel focused stop locally even if speech recognition fails. For other requests, end the session and choose **Start sharing**. Unrecognized phrases never trigger an automatic cloud handoff.

Local navigation needs the optional English weights under `speech_model/`. A source checkout missing the weights also checks the standard installed GlidePilot bundle in Applications, using only model data matching the repository's SHA-256 manifest and token file. Live sharing still works without these weights.

## Live Mac control

Open **GlidePilot.app** to load saved keys. It starts muted. Choose your microphone, enable **Control my Mac** for actions and select **Start sharing**. With GlidePilot in front, Shift–Command–A toggles control and Shift–Command–Return starts sharing. **End & mute** disconnects the stream. Escape works when the panel has focus. While muted the app cannot hear you.

During a paid session GPT-Live-1.2 receives the microphone and video of every active display, including private material that is visible on those screens. Your selected action model receives screen images and window geometry. Nearby speech can trigger actions in any app without a local confirmation prompt. **Settings → Test API** uses synthetic media and simulated controls. It still makes a paid call.

### Spoken responses

Turn **Spoken responses** on or off before sharing or during a Live session. With GlidePilot in front, use **Session → Spoken responses** or press **Shift–Command–R**. The switch starts off and remembers your choice locally. It plays the Live reply through your system audio output. Use headphones so your microphone does not pick up spoken replies or expose private information to people nearby.

Switching off discards queued speech. Microphone input, captions, desktop control and billing continue unchanged. **End & mute** stops both sharing and playback. If your output device fails, reconnect it and use **Output unavailable · Retry**. Test API and Local Navigation stay silent.

### OpenAI Live action model

With OpenAI selected, choose **Auto**, **Terra**, **Sol** or **Astra** under **Control AI** on the main panel or use **Session → Intelligence model**. A fixed selection applies throughout the next Live control session. The available choices are [GPT-6.1 Terra, GPT-6.2 Sol and GPT-6.3 Astra](https://developers.openai.com/api/docs/models). Astra is the default. The choice is saved locally for the next launch. The three models use low reasoning effort, with no request for priority billing. View-only sessions use a separate Terra worker with a small guidance tool. Live is instructed to answer ordinary questions directly. Guidance can add model charges to the Live session. It skips Quick decisions and automatic model upgrades. The control model preference stays unchanged. Project availability varies. The voice model remains GPT-Live-1.2. [Compare current API rates](https://developers.openai.com/api/docs/pricing).

**Auto** starts with Terra for routine actions. English speech cues on this Mac suggest Sol for multi-step requests and Astra for complex work. Terra can correct a first malformed action or review a refreshed screen without switching. Further problems or a first-response stall can move Terra to Sol, then Sol to Astra. Switching models never repeats an action. Auto waits for more speech before switching on weak or unfinished cues. Focus mismatches get one local window recheck. Ambiguity still blocks input. Auto releases a temporary upgrade after verification or repeated navigation progress. Task completion or an explicit task stop resets Auto to Terra. A blocker, retry limit or worker timeout preserves the current route for follow-up speech. A complex request can still use Astra directly. The router has no extra model call. Diagnostics include approximate context sizes in characters for action instructions, history, project notes and tools. History and project notes are included in the instruction count. These counts cannot identify which tokens the service cached. It sends only the model setting using [Live session updates](https://developers.openai.com/api/docs/guides/live-delegation). The panel shows the acknowledged selection. Work already underway can use the previous model. Short confirmations generally retain the current model. A short routine request or the word “and” alone no longer promotes a request to Sol. Explicit sequences, multiple operations and tasks such as drafting or reviewing can still select Sol. The router can misclassify a task. Choose a fixed model before sharing when you want predictable behavior.

For routine navigation Auto can return from Sol after two steps showing progress and from Astra after three. Sensitive operations are exempt from that navigation rule. A report that credential entry is complete can return routine work to Terra. A previously protected task keeps its model and protection. After temporary escalation from Sol to Astra, recovery returns to Sol and two further routine navigation steps can release it to Terra. A new request to change a password selects Astra. Screen changes can inform routing but cannot verify successful delivery. A stale target partway through a sequence preserves the partial receipt. Repeated stale screens alone can lead to Sol for replanning.

GlidePilot sends shorter descriptions for unchanged window lists. A repeated read-only close-up can reference the previous image when its pixels, window stack and focus match, even if the wider desktop changed. New images still accompany changed details and required rechecks. These measures reduce new input. The service may still retain prior context.

A missing or mismatched acknowledgment pauses switching. If Live reports an asynchronous validation failure for a switch, the app attempts to restore Terra once. There is no task replay. A failed correction can end sharing. Fresh observations can refer back to an identical image when the target and focus still match. Related project updates can use one transaction for up to three notes. Repeated dates in task history are grouped without dropping notes. The app keeps fixed tool usage guidance in the tool schema to reduce repeated top-level instructions. See [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching).

The model may group up to six known keystrokes, optional text and a verified Return into one `mac_keyboard` call. GlidePilot rechecks the same window and permissions before each input, requires a nonsecure editable field for grouped typing, and withholds the final Return if the field does not match. Partial inputs may already have been delivered. The model receives the resulting view to decide what to do next. No local script interprets a caption as authorization for a Live action.

### Demo mode

Click **Demo mode** on the Mac home panel before sharing. A click-through GlidePilot panel stays on the built-in screen. **Session → Demo corner** changes its position. It shows recent speech, replies, action status, microphone activity and a recording indicator. Captions may contain private information. The large controls and approval prompts prefer a spare display. The overlay does not grant permission, start sharing or start a recording. It resets to off at launch.

For a dry run, choose **Session → Test demo recording…** while muted and confirm the display. This records up to 45 seconds of the built-in screen locally with no microphone, API or computer control. Use **Stop recording** or **End test** to finish earlier. To film real tasks, enable control, start sharing and ask to record the entire built-in display. Check the selected display and confirm. Keep the task windows on that screen. The clip includes visible captions and notifications, with no audio. During the macOS full-screen animation the physical panel can slide with the desktop. For a built-in display recording started in Demo mode, GlidePilot excludes its moving panel and draws its current contents directly into the video at the selected corner. Leave Demo mode enabled throughout the take. The model receives the separate Live stream with GlidePilot windows excluded. Disabling Demo mode removes the overlay. Hiding the app can also hide it.

### Local window and display recording

After a recording finishes, GlidePilot brings the controls back within a connected display. Click the running GlidePilot icon in the Dock or choose **Session → Show Controls** to recover them manually. A pending review appears on a spare display when possible. New speech can cancel a pending review.

During Live Mac control, bring the window you want into focus and ask “Record this window.” Confirm the app and display in GlidePilot and choose **Start recording**. The 30-second prompt expires if unanswered. Recording includes everything shown inside that window, including changes of tab. Avoid private content. There is no audio track. Live sharing still sends your selected desktop context and microphone audio to OpenAI.

To capture an entire display, ask “Record the whole external display” or name the display by its ID. If several displays could match, specify which one. Check the display ID, type and size in the confirmation before choosing **Start recording**. All visible windows, notifications, changes of app and anything else shown on that display may appear in the video. A separate display stays out of the local clip. Live sharing still covers all shared displays.

Choose **Stop recording** on the panel or in the Session menu, or ask GlidePilot to stop recording. Ending sharing also stops the clip. Layout changes stop both modes. Window recording also stops when the window closes, moves or resizes. The recorder never changes targets or switches between modes automatically. Look in `~/Movies/GlidePilot/` for the verified MP4. The clip stays local.

### Task memory

Before starting a session, open **Settings → Memory** or **Session → Review task memory**. Turn on **Remember recent tasks** to keep up to 50 Live plans and task summaries across launches with no expiry. Ask “Where did we leave off?” in a later session. A new installation starts with memory off. Switching it off preserves the notes and stops automatic reads and writes. **Clear task memory** removes the notes after confirmation. Detailed logs have separate controls.

With memory enabled, a Live session sends the saved summaries to OpenAI as historical context for the voice model and, when enabled, the action model. The Live action model can save an agreed plan with goal_check even if no desktop action follows. Up to eight recent plan notes have priority over repetitive activity. A plan can be updated by a later note. Compare timestamps and use the most recent correction. View-only sessions can recall them. Local Navigation and Test API skip memory. Reading the saved notes at startup needs no extra model request. A past report cannot authorize an action. Verify the current screen before continuing unfinished work.

The local file `~/Library/Application Support/GlidePilot/recent-tasks.json` is private to your account and stored in plain text. Entries contain a timestamp, outcome and brief report or action categories. Chat actions use fixed summaries to distinguish drafts, uncertain sends and verified outgoing messages. Memory does not import journals, screenshots, full transcripts or raw tool payloads. Model summaries can contain private details or mistakes. Review them before sharing.

### Project memory

Before starting Live, enable **Remember recent tasks** and open **Settings → Memory → Projects**. **Use project memory** is off by default. With it on, Live includes selected project notes in context for the voice model and any desktop action model. Turn **Remember automatically** off for read-only project recall. Turn **Use project memory** off to stop sharing or saving project notes. Turning off task memory also stops both. Local Navigation and API tests skip project memory.

For example, say “For the Blue Kite project, our goal is to fly on Saturday. We decided to use silk.” Then say “Next step is to sew the sail.” In a new session ask “What’s left for Blue Kite?” A local background worker recognizes some explicit English goals, decisions and next steps in speech, including in view-only sessions. Short phrases may be stored verbatim. With control enabled, Live is also instructed to summarize important free-form discussions automatically using project_note. It can look up older projects with project_lookup. Both tools run alone, with up to five combined calls per speech turn. These calls can consume Live tokens. No separate paid extraction service is started. Detailed logging is optional.

Each record has a local timestamp, project, category, topic, summary of up to 320 characters and source. New decisions on the same project and topic supersede earlier ones. Open, blocked and done share a task topic. A reported outcome does not close a task automatically. Model summaries and speech recognition can be wrong, omit a detail, or assign different names to the same project. Check important decisions before acting. No note authorizes a desktop action.

Project memory has no 50-entry limit or automatic expiry. Live uses a selection of up to 3,200 characters at startup and per lookup. Retrieval uses project names, words, category and recency. It can miss older work. Historical journals and existing task lists are never bulk imported. Project notes may contain sensitive information even after filtering. They are stored unencrypted in a private SQLite file at `~/Library/Application Support/GlidePilot/Memory/projects.sqlite3`. Review notes and their sources, edit a summary, delete a note, forget a project or clear the project database while sharing is off. Deletion includes superseded versions. Separate task memory, logs and custom instructions may still contain related information. Clear those separately if needed.

### Search past conversations

Before a session, enable **Settings → Memory → Search past conversations** and **Remember recent tasks** to let the Live action model search prior speech locally on request. Search starts off on new installations. Try “What did we plan last night for the video demo?” A search covers prior GlidePilot Live journals on this Mac, excluding the active session, API tests, screenshots, tool payloads and other apps’ histories. Past speech must have been logged with detailed logging enabled. Turning off task memory disables recall even if the search preference remains on.

The model can request two searches per speech turn. A lookup scans retained journals by session start time and topic, stopping at 32 MiB or about two seconds. “Last night” means sessions starting between 18:00 yesterday and 06:00 today in local time. Each lookup can return up to six short, dated excerpts to OpenAI. These may contain private speech despite filtering. The model may choose a search incorrectly. Turn search off to prevent access through this tool. A missing match is inconclusive, especially with incomplete, expired or filtered journals.

A search creates no additional transcript archive. **Clear task memory** removes notes only. Older speech can still be found while the separate journal files remain and search is enabled. When a journal opens, GlidePilot normally retains up to 40 recent local log files and removes those older than seven days by modification time. Live replies based on recalled text can appear in new detailed logs.

On Mac, local file searches and folder listings give metadata collection about 2.4 seconds. A partial result can omit matches. Narrow the folder or search again before relying on absence or uniqueness. File actions still check the selected reference.

### Quick decisions

**Session → Quick decisions (Luna)** is on by default for live Mac control. Change it before starting a session. GPT-Live uses a [Decisions trigger](https://developers.openai.com/api/docs/guides/decisions-voice) on incoming speech transcripts while the selected action model (Astra by default) handles planning and tools. Decisions usage can incur extra API charges. View only, Test API and Local Navigation skip this feature.

Luna chooses which information to include on a desktop observation or a result after an action. Choices include button and field labels, the active window reference, a message editor check, local session counters, access status and a close-up of a verified conversation. Luna can also select a fresh overview or wait briefly for a pending screen change. After three consecutive identical checks of the same area, GlidePilot ends that task and keeps listening. A hint with moderate confidence can assist a read-only observation when two recent distinct results agree or a matching speech cue supports it. For fields, buttons and windows, a matching cue on the newest fragment can support a score of at least 0.25. A weaker window suggestion can add an active reference only alongside a matching window operation and cue. Local log and permission hints retain the stricter check. To match cues, the app holds up to 96 recent caption characters in memory until the hint is consumed, replaced, stopped or the session ends. Diagnostic events record the decision method and confidence in thousandths when available. A choice cannot run a command, grant permission, type, send or declare success. The app never waits for a choice. If it arrives too late, normal observation continues. If OpenAI explicitly rejects the trigger during setup, GlidePilot retries once without it using the same action model.

### Mac chat and local diagnostics

Check the start button for **with control** or **view only** before sharing. The latter supports narrated lessons and drawings with desktop actions disabled.

Before starting a session, choose **Session → Let the model edit and send chats directly** to let the model use clicks, shortcuts, direct typing and Return in Codex and ChatGPT. The choice is saved on this Mac. **When enabled, the model can overwrite an existing draft and send a message without asking for confirmation.** Nearby speech or a model mistake can cause unintended changes. Turn the option off to restore the chat restrictions and **Replace once** prompt. End & mute still stops sharing and control. The local typing test stays draft-only.

In direct mode the model may also use the structured chat tools below for text readback. When a structured send cannot identify a unique Send button, it can use Return once in the focused editor. A previous matching message is reported separately. The app records the selected method in the local journal. A direct click or key event confirms only input delivery. Check for the outgoing message.

If a structured send clears the composer but GlidePilot cannot see the outgoing message, delivery remains unconfirmed. A later spoken request can pair a named thread check with a different draft. GlidePilot verifies the active thread and empty composer again and reads back the new text before a separate send. A late confirmation belongs only to the original request. During this session, structured drafting blocks the same unresolved message under that thread title, even with changes to capitalization, spacing or punctuation. This check does not cover manual input, direct clicks or paraphrases.

A named Codex draft can focus the same window, check the conversation and stage text in one action call. GlidePilot checks the title macOS reports for that process and window against Accessibility. A generic app label can be resolved using the window title. Conflicting named titles stop the transaction. The diagnostic event records which source matched without adding title text. Detailed action logging can still include the requested title and message.

With direct mode off, Live with **Control my Mac** enabled checks the active Codex or ChatGPT window, conversation title and focused message field before drafting. It can check and draft in one call. Sending requires a separate step that checks the thread and exact draft again. If macOS cannot identify the thread, editor or Send button, GlidePilot stops. It does not fall back to global typing or Return.

In the restricted mode, after an unsent test, a different spoken request can prepare a new message in the same verified conversation. The app reads the current field again and asks before replacing an existing draft. Asking to send the previous draft requires a fresh exact match. A thread check alone cannot authorize the old text for a new request. Unverified writes remain blocked.

GlidePilot checks placeholder metadata, character counts and caret position to recognize suggestions. In Codex, an ambiguous suggestion with a verified, unselected caret at the start allows insertion only. GlidePilot checks the exact result and stops on a mismatch. With direct mode off, **Replace once** authorizes one replacement in the same editor with the same existing text. This can replace real unsent work. Choose **Cancel** to keep it. A changed conversation, field, selection or draft can still block the write. Sending remains a separate action.

To check typing without starting a session, open a named Codex conversation with an empty message box. Before starting a session, enable **Control my Mac**, choose **Session → Test Codex typing…**, and confirm. Click in the empty Codex box within 20 seconds and keep the pointer there. GlidePilot attempts to insert `GlidePilot test` once, checks the exact draft and leaves it unsent. For an unlabeled native Codex editor with a verified empty caret, GlidePilot sends printable keystrokes directly to that process and checks the draft in short groups. It stops on a mismatch without trying another writer. Remove the test text before continuing. The test uses no API, microphone or screen capture. The diagnostic log records field checks without the conversation title or text.

For a custom chat editor, the app can use a point inside the visibly focused field and a fresh image to check the editor even if it has no label. The field must belong to the same window and expose enough information to verify focus and text. Some Codex inputs appear as unlabeled text fields. A verified click allows one additional focus check on the original thread after two missed checks, before any typing. If direct accessibility editing is unavailable, GlidePilot can send small chunks only to the verified process, checking the thread, editor and text between chunks. Partial drafts are possible if interrupted. An uncertain write is never retried automatically. A chat.guard log entry records the failed check without field contents.

GlidePilot checks that the field clears and the outgoing message appears in the original thread. This confirms what the app displays. It cannot prove server or recipient receipt. An uncertain send is never automatically repeated. A fresh check can inspect the latest visible replies. Repeated focus or stale view failures stop the task until you speak again.

Ask for the current local session log to get its path, counters and permission status. A blocked target can still occur with full control granted. The session_log action shares that summary with the model without opening the changing file or sending its raw contents. Backend service logs are separate and unavailable.

### Custom editors and canvas controls

During Live sharing with **Control my Mac** enabled, ask for a visible action such as “Open Blender’s menu search, type cube and stop before selecting anything.” GlidePilot can use F1 through F20, numeric keypad keys, middle clicks, and left, middle or right drags with an optional modifier.

When an app draws its own editor, the model can inspect the focused field and request a separate visual typing step. GlidePilot checks the current window, visible area, permissions and secure input. It sends one printable line of up to 4,096 characters without pressing Return and returns a new image for inspection. Longer input can be interrupted. Check the visible result before continuing.

The model has to recognize focus from the screen. Within a custom canvas, macOS may not distinguish a text editor from a shortcut target. A misplaced keystroke can trigger an action. Keep credentials out of visual input and start with a disposable project. Apps that block screen capture or generated keystrokes may still need manual input.

### First pointer action and missing fields in build 43

For an initial Screen click, GlidePilot can compare the proposed target in two recent video frames with a fresh local capture before normal pointer checks. The frames remain in memory and are released when the session ends. This shortcut requires a stable owner, window geometry and target patch. It cannot establish which exact frame the model saw. A mismatch requires a new observation. It does not grant keyboard focus.

If an active app exposes no editable field, GlidePilot may request its accessibility tree using [the macOS accessibility attribute documented by Electron](https://www.electronjs.org/docs/latest/tutorial/accessibility). A supported app may keep accessibility enabled until it closes. This does not grant new macOS permissions. A missing, protected or misfocused field still prevents grouped typing. The app does not automatically resubmit an unverified message.

### Ordered actions in build 42

When both a desktop overview and a close-up are needed, the model can end one action list with observe followed by magnify. Both use one fresh capture. The first image remains the active Detail view for pointer coordinates. The read-only overview is omitted if it cannot fit. A hover with unchanged pixels can wait 160 ms for one additional local capture without moving the pointer again.

On a successful finish_task, the app sends a brief completion notice to Live. Additional delegations for the same finished turn cannot replace that worker or repeat input. Fresh speech starts a new turn. A server response already initiated can still incur usage and is included when reported.

The Live action model can send up to eight actions in one ordered `mac_control` request, including window focus, visible clicks across displays and keyboard entry. GlidePilot validates the whole list, runs it locally, checks cancellation and targets between steps and returns one result view. Coordinates stay tied to the image the model saw. A click followed by grouped typing must focus an editable field at the click location. When a check fails, earlier effects may remain. A fresh model decision is still required for an unseen target or an uncertain outcome.

Standard logs include step categories and timing without key contents or field values. Look for `sequence.step`, `keyboard.sequence`, `input.sent` and `navigation.gap` to distinguish local actions from time spent waiting between requests.

### Faster Live navigation

The Live model still authorizes actions through structured calls. Captions cannot directly issue input. The action model can use `navigate` for one to four explicit steps such as `page down,page down` in a single front window. Mixed tasks retain the 12-repetition limit on `scroll_run` at a checked location. See [long thread reviews](#long-thread-reviews) for the read-only exception. Each scroll remains limited to six lines in either direction. The three pace settings add 120, 280 or 550 ms between steps. Focus, display, target, permissions, remaining time and cancellation are checked during the sequence. Partial effects are possible. A blocked step ends the sequence. The model gets the final view and must check the result before claiming success.

Live can inspect visible macOS Accessibility controls, activate a uniquely identified control, or enter and verify a search query. This can send visible labels, roles, states and positions to the selected action provider. The search tool checks the field and compares the entered value locally before pressing Return. Ambiguous or unavailable controls still have the visual workflow. Do not retry uncertain effects blindly.

After a verified window focus or app activation, GlidePilot can send the focused region. Observe returns to the full desktop. An identical repeat observation can use a text reference to the previous image after fresh capture and exact comparison of images, focus, crop and window stack. Input checks still use local pixels. Keyboard and verified operations avoid an extra settling delay. Other operations can proceed to a fresh capture when a new video frame arrives, with a bounded wait. Audio requests lower latency on the first attempt and uses conservative buffering for recovery.

### Session duration

Before starting a session, choose **Settings → Session length** or **Session → Session length**. Options are 5 minutes (default), 10 minutes, 20 minutes and No time limit. The choice is remembered, including a previous unlimited selection. The countdown starts when Live reports that the session has started. An unlimited session shows elapsed time. **End & mute** stops locally. A disconnect or service limit can still end the session. Paid API tests keep their separate 25- or 27-second limits.

When the first reported response from a worker or a changed model costs an estimated $0.10 or more, diagnostics record `cost.restart`. On a subsequent delegation in the same turn, Auto can remind Live once to use existing verified results. This cannot undo a charge or enforce a spending limit.

The dollar amount next to the timer estimates active video time at [$0.07 per minute including audio](https://developers.openai.com/api/docs/pricing#live-session-duration), prorated per whole second and rounded to US cents for display. Five, ten and twenty full minutes correspond to $0.35, $0.70 and $1.40. Both displays use a single video stream. The panel adds reported Terra, Sol and Astra usage to the video amount. The estimate counts cached reads, writes and output separately, using Standard short or long rates. It assumes 30-minute writes when the service supplies only an aggregate write count. A partial estimate can reflect outstanding responses, missing token details or an unrecognized model. Tools, Decisions, account adjustments and unreported usage can change your bill.

While muted, enable **Session → Show alert at estimated $2 per session** for a visual warning. It starts off and never stops sharing. Use **End & mute** to disconnect. Check the API dashboard for billed totals. Local diagnostics include model changes and available token counts. The ordinary_tokens field is reported input minus cache reads and writes. It is already included in the input total. Routing does not log caption text. The existing detailed logging switch still controls transcript logging.

### Bluetooth microphones

If a microphone fails to open, GlidePilot refreshes the device list and retries the selected microphone twice. It looks for a unique input with the same name and can adapt to a new index, rate or audio buffer size. It does not switch to a different named microphone. For a missing input, reconnect the headset and use **Settings → Refresh devices**. The local event `mic.open_failed` records the numeric audio error code when available, the attempt and sample rate.

### Visual interaction

Speak normally. Live interprets your request and its action model chooses where to click or type. It can inspect a close-up without changing the window or choosing a screen. The model can keep the same close-up through a series of edits. It receives the refreshed region and the number of pixels that changed. The pointer check captures its comparison image at the same scale as the selected view. A click in a background window may activate it first. The model checks the next image for the result. A hidden control, protected field, changed target or missing permission can still prevent an action.

During Mac control, desktop tool results can include fresh compressed screenshots or details from both shared displays. These go to the selected action provider as additional image input and can increase API charges. GlidePilot keeps this image processing in memory and excludes pixels from every log. Detailed local logs can include captions and typed text. Tool output may contain private information. A model can still misread text, target the wrong item or report an incorrect result.

### Task recovery and download progress

The driver reports failed actions. The model decides when to recover or finish. The panel shows the current exchange. For a named download, the model can wait locally for the completed file for up to a minute, subject to the session limit. You can interrupt the wait. A finished download still needs a separate action to open it.

### Interruption handling

Microphone volume never controls input. When a new transcript event arrives after a gap of at least 1.25 seconds, the driver cuts off the earlier worker and its queued actions. A completed task cannot be automatically restarted on the same speech turn. New input also interrupts a navigation sequence within that gap. A stop or a correction such as “actually, the other one” can revoke work within that gap. Interruptions discard queued reply audio, including partially played buffers. They cannot undo input already delivered. Only timing and interruption flags reach the action driver. A clear continuation can carry forward a short-lived hint about the prior zoom region if keyboard focus still matches. No old image authorizes input after a new delegation. When speech interrupts a tool call, GlidePilot reports the cancellation to Live immediately. Live can then decide whether to continue with a fresh request. Late results from the interrupted task are discarded. If another action arrives for a completed task, the driver reports its cancellation so Live can handle the next request. A pause inside a request can interrupt it. Sound or recognition delays and overlapping speech can still affect this. **End & mute** remains the immediate local stop.

### Local files and applications

During Live control the model can search by name, list a folder, inspect metadata, open or reveal an item, launch a specific app, open a document with an app, make folders, copy, move, rename or move an item to Trash. Use ordinary requests such as “Find the most recent PDF in Downloads” and “Put a copy in Documents.” There is no per-step prompt. The user can stop sharing locally. A file change already committed may persist.

The service uses Spotlight, direct checks in common locations and a bounded folder search. A named folder can be on a mounted volume, in iCloud Drive or anywhere accessible to the account. Unindexed locations may need a folder name or path. Large searches can be partial, and macOS access restrictions and Gatekeeper still apply. The service never replaces an existing item. It returns a new reference after moving or renaming an item. An open request means macOS accepted the request. A running app is reported separately if its bundle path matches.

During Live control the selected action provider receives matched filenames, paths, types, dates, sizes and action results, including information from outside the visible windows. Files opened on screen can become visible in the video. The file tool does not upload file contents or accept shell commands. Standard diagnostics omit filenames and paths. Detailed logs may include both.

### Window control and dragging in 0.9.1

The driver requests app activation and window focus separately. It checks the result before sending input. The model can use move_window to position a window on either screen or mac_drag to move an item between visible targets. Dragging follows the shared display edge. If the task is cancelled during the gesture, GlidePilot sends Escape and releases the button. The receiving app decides whether it accepts a drop. Check the result on screen. Some apps can ignore Escape or apply a change before release.

### What changed

The model interprets speech and the screens together. GlidePilot displays captions. The desktop driver receives structured commands only. It does not match your words against button names, classify your request, rewrite expressions, count retries or ask the model to justify a click. Distinct API calls can deliberately repeat an action. Retransmission with the same call ID gets ignored.

The model can observe both screens, focus or manage windows, open installed apps, navigate to HTTPS addresses, inspect a magnified region, point, click, double-click, right-click, scroll, type and use keyboard shortcuts. Verified coordinates, window identity, coverage, secure field protection and macOS permissions still apply. If a target moves or is covered, the driver returns the failure to the model. It does not guess a replacement.

The model decides when a task ends. GlidePilot handles explicit English disconnect requests directly from Live speech transcripts. Use **End & mute** for an immediate local stop. It cancels pending actions. Inputs already delivered cannot be recalled. Check the result before repeating an action. View-only mode exposes only passive guidance.

### Local verification

The source test tests/native_files.py builds a disposable receipt viewer, searches for and copies the app, then checks that macOS actually launched it and delivered a local note. It requires the Apple command line developer tools. No API call is made.

The bundle executable accepts `--check-inbox` and `--check-displays`. These diagnostics use disposable test windows and no API call. The sample inbox exercises text entry, selection and archiving. The display check verifies a combined frame, a visual click on each screen, repeated focus switches, two native test drops, moving a window across displays and back, and closure of both temporary windows. They test the device layer independently of the model.

## Detailed local logs

Choose **Settings → Detailed local logs** before sharing, or **Session → Detailed local logs** at any time during Live or Local Navigation. The switch defaults to off and remembers your choice. A “Detailed logs on” label appears while enabled. Switching it off saves the current transcript up to that point and stops logging new private text. It leaves earlier entries on disk. Use **Show logs** to find and remove old files in Finder.

Detailed logs are plain text. They can include private speech as text, assistant replies, app messages, typed text, paths, URLs, visible control labels, window information and tool results. GlidePilot filters the configured API key and common credential patterns. Free-form text may still expose sensitive information. Avoid dictating secrets. Do not share logs without reviewing them. The journal does not store raw audio, screenshots or network headers. API tests and startup logs always use standard diagnostics.

- Read `transcript.message` for the conversation. Input is what GlidePilot heard and output is its reply. A pause can split a long message. The first fragment time is `first_ms` for Live.
- Read `panel.message` for status and error text before shortening for display. `backend.message` contains any final assistant text returned by the action model.
- Follow the same `seq` from `tool.received.arguments` to `action.result.message` and `tool.returned.output`. These show the requested steps, local outcome and text returned to the model. Check partial results before retrying an action.
- Use `speaker.setting`, `speaker.open`, `speaker.closed` and `speaker.error` to check audio output separately from microphone input.

## Find the last session

Open **GlidePilot.app** to use your saved keys. It opens GlidePilot muted. In the main window, open **Settings** with the gear or ⌘,. **Show logs** selects the current attempt in Finder. After reopening the app, sort by Date Modified and look for the latest file with `"mode":"stream"` in its first line.

Each press of **Start sharing** or **Settings → Test API** creates a local JSON Lines file in `~/Library/Logs/GlidePilot`. App launches also have their own file for task status and uncaught Python errors. Each line includes the local time, milliseconds from start and build number. If writing fails, the panel shows **Local log unavailable**. Logs are private to your account. GlidePilot prunes them at log creation after seven days or 40 files and stops writing an individual file at 2 MiB for standard logs or 8 MiB for detailed logs.

- Check `preflight.blocked`, `session.error`, `api.error`, `mic.stats` and `media.stats` for permissions, network problems and gaps in audio or video. Packet and frame counts describe local activity. They cannot prove the server received every packet.
- Follow `delegation.created`, `tool.received`, `action.plan` and `action.result`. The sequence number links each tool call to its result. The standard log omits the words of your request, keystrokes, URLs, images, audio and window titles.
- A delivered click means macOS received input. It does not establish that the task succeeded. A failed target check is returned to the model, which can choose a different step.

### Measuring navigation

The journal records `audio.quiet` after about 240 ms below a volume threshold. Subtract `delay_ms` from its timestamp for an approximate last loud packet. Noise and quiet speech can skew this estimate. It never controls actions. `last_input_ms` on `delegation.created` measures time since the latest incoming speech fragment. `navigation.first_tool`, `navigation.first_input` and `navigation.end` measure from delegation to the first tool, first posted input and terminal task call. Local first-input timing starts at final recognition. Application launches may have no posted input event. `navigation.gap` includes transport, remote processing and any other delay until the next call. These events cannot prove visible success.

Run the following from the GlidePilot source subdirectory, replacing the journal filenames with your samples.

```sh
python navigation_timings.py baseline.jsonl candidate.jsonl
python -m unittest discover -s tests -p test_navigation.py
PYTHONPATH=. python tests/navigation_speech.py
```

The first command reports aggregates per file without printing session content. The speech check requires the optional model and macOS Samantha. It uses synthesized audio with no microphone or desktop input. Final decode time excludes speaking, endpoint detection and input delivery.

For a controlled model comparison, use the menu or set `GLIDEPILOT_ACTION_MODEL` for a temporary launch override. The override takes priority over the saved choice. Live still uses `gpt-live-1.2`. If the project cannot access the selected intelligence model, choose another model while muted. Only an explicit missing-model rejection for a custom launch override can retry Luna once during negotiation. Exclude runs with `model.fallback` from a comparison. No retry occurs for a timeout or a live task. Live tests cost money and share all displays.

Repeat the same disposable browsing tasks under each setting with the same windows and microphone. Compare first input, inter-call medians, tool and inspection counts, and task time. Separately check successful outcomes, wrong targets, interruptions and retries. A model-reported finish is not independent verification.

## Run from source on a Mac

1. Use a checkout containing `MAC_BUILD = 118` in `GlidePilot/app_version.py`. Open the inner `GlidePilot` folder containing `Launch.command`.
2. Use Python 3.12 **with Tk** for this checkout. The macOS installer from https://www.python.org/downloads/macos/ normally includes Tk. If you use Homebrew, install a Python version and its matching `python-tk` package (for example `brew install python@3.12 python-tk@3.12`).
3. In Terminal, run the launcher from that folder.

   ```bash
   GLIDEPILOT_PYTHON=python3.12 bash Launch.command
   ```

   The launcher creates a local virtual environment and installs the dependencies in `requirements.txt`. It changes no system security settings. After setup, running the same launcher reuses the environment.
4. The app opens muted. For a local rehearsal choose **Session → Test demo recording…**. It requires screen recording access. For Live, enter your own API key in Settings.

## Verification

Run the following in the source directory with dependencies installed and a graphical login for the second test.

```bash
python3 tests/make_fixtures.py
python3 -m unittest discover -s tests
python3 tests/gui_smoke.py
```

The first suite covers the action policy, frame checks, simulated Claude process and loopback HTTP adapters. The GUI test exercises Live startup, mode switching, device and model controls, annotation cleanup and separate legacy test fixtures. Run `GlidePilot.app/Contents/MacOS/GlidePilot --smoke-test` to repeat this inside the bundle.

## Rebuild the Apple Silicon app

Use an ARM64 python-build-standalone CPython 3.12 install-only tree with Tk and the packages from requirements.txt installed in its site-packages. Run the builder with a Python that has Pillow and an available C compiler. Supply an empty destination directory.

```bash
python3 tests/make_fixtures.py
python3 macos/build.py /path/to/standalone/python /path/to/destination
```

Build 118 targets Apple Silicon macOS 14 and newer. The tested local build reused an existing standalone runtime and compiled its entry point with Clang. A new build has its own signature. The optional launcher must be pinned to the verified app signature before use. Only test native clicks and typing on non-sensitive content. This is experimental software.

Both Mac builders make Python module directories read-only before signing. This keeps imports from adding bytecode files that invalidate the signature. Run development scripts against the checkout. If a helper needs the packaged runtime, start Python with `-I -B`. Verify the extracted app with `codesign --verify --deep --strict GlidePilot.app` after packaging.

## Isolated desktop check on macOS

Run `GlidePilot.app/Contents/MacOS/GlidePilot --desktop-check` to start a live five-request test using your Codex sign-in. It opens the bundled GlidePilot Test Pad and asks for permission to control that helper. On macOS 27.3, check Privacy & Security → System & App Protection Override. Select only the test pad where available. Normal sessions still require screen recording. The check sends only images of the test form. It permits three specific click targets and a fixed test phrase, with every action restricted to the helper process. Closing the helper or switching focus interrupts the check. It writes a private results.txt under a temporary gp-report- folder.

With per-app control, single clicks use the native Accessibility control at the proposed point. Text input uses Quartz keyboard events sent to the approved process. Pointer movement, scrolling, double-click and right-click are unavailable in this mode.

## Displays and window changes in target-window tests

Choose the app with its intended window in front on either screen. GlidePilot captures that window by its macOS window number. With separate Spaces enabled, the app stops an interactive session before sharing or clicking a window that crosses a screen edge. Move the entire window onto one screen before restarting. With a shared desktop, GlidePilot checks the visible pixels at each spanning-window click and stops if it cannot confirm a match. Controls outside the window, such as the menu bar and separate popovers, are outside the image. A new window opened by the same app can become the front window at the next observation. Moving the window or changing screen geometry invalidates pending input. Keep all controls visible and check the preview before approving.

## Live Safari and TextEdit checks on macOS

The signed-in ChatGPT via Codex route is required. These opt-in checks post real clicks and keyboard events. Only run them on a disposable copy of the bundled test document and the locally served fixture. They use the regular input driver and a restricted, cropped window capture. Interactive sessions capture the entire target window. Keep private content out of that window.

Use the application bundle itself with Launch Services. From the directory containing GlidePilot.app, run `open -n "$PWD/GlidePilot.app" --args --check-permissions`. The temporary directory named gp-apps-* under $TMPDIR contains results.txt. For a live check, macOS must report screen access and full control for this build. A locally signed rebuild can require new grants in System Settings.

- For Safari, from GlidePilot/tests/fixtures, run `python3 serve.py`. In a separate Safari window, open http://127.0.0.1:49274/check. From the bundle directory run `open -n "$PWD/GlidePilot.app" --args --check-safari`. Stop the local server when finished.
- For TextEdit, copy the provided RTF to a temporary directory under its original filename, then open that copy. From the bundle directory run `open -n "$PWD/GlidePilot.app" --args --check-textedit`.
- Keep the target window clear. Switching focus, covering the point or changing the test content can interrupt the check. The driver checks a full-display macOS Dock layer against the actual control or a local pixel comparison before allowing a click. Other covering windows still block input. Results and test crops are stored under a new gp-apps-* directory in the private temporary folder.

### Spanning-window checks

For two side-by-side displays, use the disposable fixtures described above and replace the single-screen flags with `--span-safari` and `--span-textedit`. These two diagnostics never dispatch pointer or keyboard events. They reposition the test fixture only. Normal sessions do not reposition windows.

With separate Spaces enabled, the two spanning checks automatically use a no-input diagnostic. Each check positions its disposable window, verifies that normal window capture is blocked, sends only a test crop via ChatGPT and passes the proposed hidden click to the production guard. There is no event delivery in this branch. The underlying screen comparison is local and never written to the test log as an image. Use only the supplied fixtures.

## Audio diagnostics and voice integration

Microphone capture has a bounded buffer separate from recognition. Idle gaps are silent. If a gap breaks a recognized phrase, GlidePilot discards that fragment and shows a brief retry prompt. A device that stops sending samples produces a separate error.

- Run the app via Launch Services with `--mic-test` to request microphone access and test for 18 seconds. This diagnostic speaks “Status” after 12 seconds. It never executes commands and only logs aggregate counts and whether the test word was recognized in a private gp-mic-* temporary folder.
- With the disposable local Safari page or a fresh copy of GlidePilot TextEdit Voice 731.rtf in front, use `--voice-safari` or `--voice-textedit` respectively. These opt-in tests synthesize speech locally, select the running app, request “enter blue sky”, start, confirm sharing and approve the test steps. They use ChatGPT via Codex and perform real input. Only the test crop, test instructions and action history are shared. They use the restricted test driver in place of the interactive observation loop. The tests do not take commands from the room.
- A locally signed version may need fresh macOS permissions even if an older copy was allowed. A future build may require authorization again.

# Saved API keys on Mac

Open **GlidePilot.app** or its matching **GlidePilot Start.app**. Both open the same muted app. GlidePilot reads the two independent, local login Keychain items on launch. The optional launcher checks the app identifier and signed build hash before opening the app.

1. While sharing is stopped, open **Settings**. Paste your OpenAI project key in **OpenAI API key** and choose **Save to Keychain**.
2. For mixed mode, choose **OpenAI + Claude**. Paste the Anthropic key in its own masked field and choose **Save to Keychain** beside **Test Claude**. Saving makes no API calls.
3. Look for **Saved in your Mac Keychain**. Both keys work immediately. OpenAI only leaves the Anthropic item intact and sends no requests to Anthropic.

Unsaved edits apply only to the current run. Clearing a field never deletes the saved item. To replace a key, select its entire contents, paste the new key and save. **Forget key…** asks before removing that provider’s local copy. This cannot revoke the key with its provider.

The item names remain **GlidePilot OpenAI API key** and **GlidePilot Anthropic API key** across updates. A new signature may require macOS approval to access an existing item. If access fails, use **Retry Keychain** after unlocking your Mac. Only approve the expected app. A key previously entered just for one run must be saved once.

Before loading any code, the packaged app checks that its files are unchanged since signing. It refuses to open if they were edited. The packaged app accesses Keychain in process. No saved key goes into launcher arguments, environment variables, preferences or logs. Source runs and diagnostic tests do not automatically read the login Keychain. Explicit environment keys override the corresponding field for that run only.
