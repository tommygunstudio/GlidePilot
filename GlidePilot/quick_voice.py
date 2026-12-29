"""One spoken request. OpenAI Live handles recognition, delegation and speech."""
import asyncio
from dataclasses import replace
import annotations
import quick_ink
import view_guidance
from mac_actions import same_patch
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import quick_context
from pathlib import Path
import threading
import time

import numpy as np

from live_api import LiveError
from live_desktop import DesktopSource, refresh_audio
from proactive_actions import unlocked
from visual_loop import focus, output_event

SILENCE = bytes(1920)  # Live mono 48 kHz / 20 ms
MAX_SECONDS = 120


def detector(model=Path(__file__).resolve().parent/'speech_model'/'silero_vad.onnx'):
    # No local recognizer, language model, transcript or audio file.
    import sherpa_onnx as sherpa
    if not model.is_file():
        raise LiveError('Missing voice activity detector. Check the speech model files.')
    config = sherpa.VadModelConfig()
    vad = config.silero_vad
    vad.model = str(model)
    vad.threshold = .5
    vad.min_silence_duration = 1.05
    vad.min_speech_duration = .16
    vad.max_speech_duration = 50
    return sherpa.VoiceActivityDetector(config, buffer_size_in_seconds=55)


def catch_up(packets, speed=1.25):
    """Pitch-preserving catch-up for a cold connection. Never speed live input."""
    import av
    graph = av.filter.Graph()
    source = graph.add_abuffer(sample_rate=48000, format='s16', layout='mono')
    tempo = graph.add('atempo', str(speed))
    sink = graph.add('abuffersink')
    source.link_to(tempo)
    tempo.link_to(sink)
    graph.configure()
    # Pad both ends so the filter can flush even a very short final syllable.
    data = b''.join([SILENCE]*3 + packets + [SILENCE]*3)
    frame = av.AudioFrame(format='s16', layout='mono', samples=len(data)//2)
    frame.sample_rate = 48000
    frame.planes[0].update(data)
    source.push(frame)
    source.push(None)
    output = bytearray()
    while True:
        try:
            output.extend(sink.pull().to_ndarray().tobytes())
        except av.error.EOFError:
            break
    size = len(SILENCE)
    if abs(len(output) - len(data)/speed) > 3*size:
        raise ValueError('Unexpected audio duration')
    output.extend(bytes(-len(output) % size))
    return [bytes(output[i:i+size]) for i in range(0,len(output),size)]


class CommandSource(DesktopSource):
    """Stream from the first tap. Keep the action boundary on the Live event loop."""
    one_shot = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.packets = deque()
        self.tail_lock = threading.Lock()
        self.capture_done = threading.Event()
        self.reader = None
        self.online = False
        self.streaming = False
        self.released = False
        self.owner = None
        self.early_owners = set()
        self.early_responses = set()
        self.early_calls = set()
        self.sent_at = self.last_audio = self.last_caption = None
        self.busy_at = None
        self.output_chars = 0
        self.target = None
        self.speaker.refresh_output = refresh_audio
        self.playback_wait = None
        self.completed = False
        self.context_scope = self.turn = None
        self.previous = []
        self.point = None
        self.ink_window = self.patch = self.lookup = self.lookup_text = None
        self.ink_receipt = self.ink_ref = self.captured_at = None
        self.reserved = False
        self.pointed_window = None
        self.effects = deque(maxlen=12)
        self.private_turn = False
        self.incomplete = False

    def bind(self, recent, credentials):
        self.previous = []
        self.context_scope = None
        self.point = quick_context.pointer(self.driver, self.did)
        target = self.ink_window = quick_context.window(self.driver)
        self.pointed_window = quick_ink.pointed_window(self) if self.guidance and not target else None
        if target and recent is not None:
            # A process-local account discriminator, never persisted or transmitted.
            self.context_scope = (target, self.actions, self.claude_model, hash(credentials),
                                  self.did.layout, self.live_language)
            self.previous = recent.take(self.context_scope)
        elif recent is not None:
            recent.clear()

    def note_result(self, kind, outcome):
        if kind and kind.startswith('chat_'):
            self.private_turn = True
        if outcome in ('blocked', 'cancelled', 'failed', 'error'):
            self.incomplete = True
        elif kind and kind not in ('observe', 'magnify', 'finish_task', 'goal_check'):
            self.effects.append(kind)

    def prepare(self):
        if self.actions:
            self.target = focus(self.driver)
        self.check_target()
        # Both checks must succeed before opening the microphone or billing.
        with ThreadPoolExecutor(max_workers=1) as pool:
            ready = pool.submit(detector)
            self.prepare_desktop()
            first = self.screen.get()
            if self.guidance and self.point and self.context_scope:
                self.patch = quick_ink.fingerprint(first,self.point['xy'])
            vad = ready.result()
        if self.stop.is_set():
            return
        self.mic.open(refresh=True)
        self.reader = threading.Thread(target=self.capture, args=(vad,), daemon=True)
        self.reader.start()

    def capture(self, vad):
        # Negotiation can take seconds. Drain the small device queue even while
        # connecting, keeping onset audio if the speaker starts immediately.
        try:
            try:
                if self.stop.is_set():
                    return
                self.report('status', 'Listening')
                self.read_speech(vad)
            finally:
                self.mic.close()
        except Exception as exc:
            self.log('session.error', exc=exc)
            if not self.stop.is_set():
                self.report('error', str(exc) if isinstance(exc, LiveError)
                            else 'Audio interrupted. Command cancelled.')
                self.stop.set()
            return
        if not self.stop.is_set():
            # Only trim a contiguous quiet suffix after the full 1.05 s
            # endpoint. In view-only mode allow low room noise after the VAD
            # endpoint, retaining at least 350 ms. Never skip interior pauses.
            limit, peak = 30, 16
            if self.guidance:
                limit, peak = 35, 96
            with self.tail_lock:
                for _ in range(min(limit, len(self.packets))):
                    samples = np.frombuffer(self.packets[-1], '<i2')
                    if samples.max() > peak or samples.min() < -peak:
                        break
                    self.packets.pop()
            self.captured_at = time.monotonic()
            self.log('command.captured', packets=self.mic.packets)
            self.report('status', 'Working')
            # Publish success only after a clean endpoint and hardware close.
            self.capture_done.set()

    def read_speech(self, vad):
        pending = np.empty(0, dtype=np.float32)
        heard = False
        start = time.monotonic()
        lead = deque(maxlen=30)
        while not self.stop.is_set():
            now = time.monotonic()
            if now - self.mic.last > 3 or self.mic.dropped or self.mic.overflows:
                raise LiveError('Audio interrupted. Command cancelled.')
            if not heard and now - start >= 8:
                raise LiveError('No speech detected. Try the shortcut again.')
            if now - start >= 45 or self.mic.packets > 2250:
                raise LiveError('Command too long. Cancelled. Use Start for ongoing Live.')
            if not self.mic.frames:
                self.stop.wait(.005)
                continue
            packet = self.mic.read()
            samples = np.frombuffer(packet, '<i2').reshape(-1, 3).mean(axis=1, dtype=np.float32)
            pending = np.concatenate((pending, samples / 32768))
            while len(pending) >= 512:
                vad.accept_waveform(pending[:512])
                pending = pending[512:]
                heard = heard or vad.is_speech_detected()
            if heard or self.online:
                if lead:
                    # Only discard quiet pre-roll. Keep at least 400 ms
                    # including the detector's 160 ms onset confirmation.
                    while self.guidance and heard and len(lead)>20:
                        audio = np.frombuffer(lead[0], '<i2')
                        if audio.max()>96 or audio.min() < -96:
                            break
                        lead.popleft()
                    self.packets.extend(lead)
                    lead.clear()
                self.packets.append(packet)
            else:
                lead.append(packet)
            if not vad.empty():
                if not heard or self.mic.dropped or self.mic.overflows:
                    raise LiveError('Incomplete speech. Command cancelled.')
                return

    def check_target(self):
        if not unlocked() or (self.actions and focus(self.driver) != self.target):
            raise LiveError('The active window changed or the Mac locked. Command cancelled.')

    def session(self):
        options = super().session()
        if self.context_scope and quick_context.window(self.driver) != self.context_scope[0]:
            self.previous = []
            self.context_scope = None
        if self.research and self.previous and self.previous[-1].get('_public'):
            self.research.topic.remember(self.previous[-1]['_public'])
            self.research.topic.saved_at=time.monotonic()
        context = quick_context.hints(self.point, self.previous)
        worker = self.claude_options or options.get('delegation', {}).get('responses')
        if worker:
            if self.claude_options and not self.claude_prefix:
                self.claude_prefix = len(worker['instructions'])
            worker['instructions'] += context
        options['instructions'] += context + (
            ' Quick Command mode. Listen to one streamed spoken request. ' +
            ('For work needing tools, delegate to the client immediately while listening. '
             'GlidePilot will hold the delegation until the microphone closes. '
             if self.claude_options else 'Wait for Quick Command complete before delegating. ') +
            'Speak only after Quick Command complete. No greeting, '
            'acknowledgment or invitation to continue. Consider the whole utterance, '
            'including corrections. Follow the normal delegation and safety rules. '
            'If unclear, explain briefly without acting. Give a short spoken answer '
            'after the work is verified. Answer simple visual questions directly from '
            'the stream. Delegate requests for annotations and operations.')
        return options

    def connected(self):
        if self.online or self.stop.is_set():
            return
        self.online = True
        # The first audio send runs on this same event loop. The capture
        # thread only appends at the right, and locks before trimming the tail.
        # Only view-only commands use the shorter reserve and faster replay.
        # Keep the splice away from newly arriving audio and preserve pitch.
        reserve, minimum, speed = (14, 40, 1.5) if self.guidance else (30, 60, 1.25)
        with self.tail_lock:
            count = min(300, len(self.packets) - reserve)
            if count < minimum:
                return
            # Join the untouched audio at the quietest nearby frame boundary.
            def level(i):
                return sum(np.abs(np.frombuffer(self.packets[j], '<i2').astype(np.int32)).max()
                           for j in (i-1, i))
            count = min(range(count, max(minimum-1, count-15), -1), key=level)
            original = [self.packets.popleft() for _ in range(count)]
            try:
                faster = catch_up(original, speed)
            except Exception:
                self.packets.extendleft(reversed(original))
                self.log('command.catchup_unavailable')
                return
            self.packets.extendleft(reversed(faster))
        self.log('command.catchup', packets=count-len(faster))

    def pcm(self):
        if not self.online or self.stop.is_set() or not self.packets:
            return SILENCE
        if not self.streaming:
            self.streaming = True
            self.log('command.streaming', packets=len(self.packets))
        with self.tail_lock:
            return self.packets.popleft() if self.packets else SILENCE

    def input_activity(self, now, **kwargs):
        # One unclaimed utterance can span multiple transcript bursts. Keep the
        # prefix, including negations. Normal interruption rules resume at release.
        if not self.released and self.last_input is not None:
            self.last_input = now
            return
        super().input_activity(now, **kwargs)

    def hold_event(self, c, event):
        """Reject provisional OpenAI plans. Only retain a Claude delegation ID."""
        kind = event['type']
        if kind == 'session.output_transcript.delta':
            return not self.released
        if kind == 'session.delegation.created':
            meta = event.get('delegation') or {}
            if not isinstance(meta, dict):
                return True
            owner = meta.get('id')
            if self.released:
                return owner in self.early_owners
            if isinstance(owner, str) and owner:
                self.early_owners.add(owner)
                if c.claude and meta.get('target') == 'client':
                    self.owner = owner
            if isinstance(meta.get('response_id'), str):
                self.early_responses.add(meta['response_id'])
            return True
        if kind != 'response.event' or c.claude:
            return False
        response = event['event']
        rid = response.get('response_id') or (response.get('response') or {}).get('id')
        owner = event.get('delegation_id')
        item = response.get('item') or {}
        identity = item.get('call_id')
        if (self.released and owner not in self.early_owners and rid not in self.early_responses
                and identity not in self.early_calls):
            return False
        if rid:
            self.early_responses.add(rid)
        if c.estimate:
            c.estimate.observe(response)
        if (response.get('type') == 'response.output_item.done' and item.get('type') == 'function_call'
                and isinstance(identity, str) and identity and identity not in self.early_calls):
            self.early_calls.add(identity)
            c.send(output_event(identity, 'Cancelled before speech ended. No action ran. '
                                'Discard this plan. Wait for the complete request.'))
        return True

    def backend(self, c, event):
        # Also guard direct worker calls and the synchronous priority-tool path.
        if self.released and not self.stop.is_set():
            super().backend(c, event)

    def prepare_mark(self, c, now):
        # Overlap perception with settling the final transcript. No authority
        # transfers with this result. Discard it on any change to the words.
        if (not self.guidance or not self.visual or not self.online
                or not (self.ink_window or self.pointed_window)
                or self.last_input is None or self.stop.is_set() or c.closed
                or not self.capture_done.is_set()):
            return
        text = c.transcripts['input']
        # Reserve a real delegation on the first relevant speech fragment.
        # The reservation cannot draw, authorize input or start Claude.
        if (c.claude and not self.owner and not self.reserved
                and quick_ink.guide_prefix(text)):
            self.reserve_guide(c)
        if self.lookup_text == text:
            return
        self.lookup_text = text
        if self.lookup:
            self.lookup.cancel()
            self.lookup = None
        request = quick_ink.parse(text,self.point,self.previous)
        if not request or (not self.ink_window and request.mode!='pointer'):
            return
        prior = self.previous[-1] if self.previous else {}
        async def lookup():
            try:
                return await asyncio.to_thread(quick_ink.prepare,self,request,prior)
            except Exception:
                return None  # Capture or local Vision unavailable. Use normal guidance.
        self.lookup = asyncio.create_task(lookup())
        c.work.add(self.lookup)
        self.lookup.add_done_callback(c.work.discard)
        self.log('command.lookup')
        # A genuine Live client delegation can arrive during the final quiet
        # period. hold_event keeps it inert until release() checks all gates.
        if c.claude and not self.owner and not self.reserved:
            self.reserve_guide(c)

    def reserve_guide(self, c):
        self.reserved = True
        token = 'gp_guide_ready'
        c.finish_notices.add(token)
        c.send(dict(type='session.thinking.append',delegation_id=None,event_id=token,
                    content='If visual guidance is requested, delegate to the client now. '
                            'Stay silent. Wait for Quick Command complete and verified results.'))

    async def try_mark(self, c, owner, gen):
        """Only called by a live, recognized delegation, never by caption events."""
        cancel, text = self.cancel, self.lookup_text
        def current():
            return (self.guidance and self.visual and self.released and self.capture_done.is_set()
                    and self.online and not self.packets and not self.stop.is_set()
                    and not self.closed and not c.closed and c.ready and time.monotonic()<c.deadline
                    and owner and owner == c.delegation_id and owner in c.seen_delegations
                    and self.generation == gen and not cancel.is_set()
                    and text == c.transcripts['input'] and unlocked()
                    and (quick_context.window(self.driver)==self.ink_window if self.ink_window
                         else self.pointed_window and quick_ink.pointed_window(self)==self.pointed_window))
        if (gen!=1 or not self.lookup or self.ink_receipt or self.view or self.pending or self.calls
                or self.action_lock.locked() or not current()):
            return
        async with self.action_lock:
            try:
                prepared = await asyncio.wait_for(asyncio.shield(self.lookup),.35)
                if not prepared or not current():
                    return
                view,args = prepared
                if (view.generation!=0 or time.monotonic()-view.captured > 1.25
                        or view.scope!=self.did or view.crop
                        or args['kind'] not in ('show_arrow','show_circle')):
                    return
                step = view_guidance.parse(args)
            except Exception:
                return  # No draw attempted. Fall back to ordinary model guidance.
            self.view = replace(view,generation=gen)
            # After dispatch, even a lost receipt must never replay a mark.
            self.ink_receipt = 'Could not verify the guide. Do not repeat it.'
            try:
                result = await asyncio.to_thread(annotations.run,self,step,current,same_patch)
            except Exception:
                result = ''
            verified = result.startswith('Verified')
            if verified:
                self.ink_receipt = 'The requested guide is verified on screen. Confirm briefly. Do not repeat it.'
                self.ink_ref = dict(xy=[args['x'],args['y']])
                self.patch = quick_ink.fingerprint(view.pixels,self.ink_ref['xy'])
                self.log('command.mark',kind=args['kind'],
                         duration_ms=round(1000*(time.monotonic()-self.captured_at)))
            self.note_result(args['kind'],'verified' if verified else 'blocked')
            self.report('action' if verified else 'blocked',
                        'Guide drawn.' if verified else 'Could not verify the guide.')
            return self.ink_receipt

    def responses_mark(self,c,owner):
        if not self.lookup or not self.released or not self.guidance or c.claude:
            return
        gen = self.generation
        async def show():
            receipt = await self.try_mark(c,owner,gen)
            if receipt and not self.stop.is_set() and not self.cancel.is_set() and self.generation==gen:
                token = 'gp_guide_result'
                c.finish_notices.add(token)
                c.send(dict(type='session.thinking.append',delegation_id=None,
                            event_id=token,content=receipt))
        task = asyncio.create_task(show())
        c.work.add(task)
        task.add_done_callback(c.work.discard)

    async def issue_guidance(self,c,item,gen,seq,cancel):
        if self.ink_receipt:
            # The OpenAI worker may already be generating its own tool call.
            # Return the UI receipt once per call ID without reapplying anything.
            if not cancel.is_set() and gen==self.generation and not self.stop.is_set():
                status = 'blocked' if self.incomplete else 'verified'
                self.return_tool(c,item['call_id'],seq,status,self.ink_receipt)
            return
        await super().issue_guidance(c,item,gen,seq,cancel)

    def release(self, c, now):
        if not self.online or not self.capture_done.is_set() or self.packets:
            return
        if self.sent_at is None:
            self.sent_at = now
        # Let the end of the WebRTC stream and late caption fragments arrive.
        if self.last_input is None or not c.transcripts['input'].strip():
            if now - self.sent_at >= 6:
                raise LiveError('No clear voice request received. Command cancelled.')
            return
        if now - self.sent_at < .2 or now - self.last_input < .45:
            return
        self.check_target()
        if self.previous and quick_context.window(self.driver) != self.context_scope[0]:
            raise LiveError('Window changed during a follow-up. Ask again in the intended window.')
        if self.stop.is_set() or self.closed or c.closed or now >= c.deadline:
            return
        self.released = True
        self.log('command.released')
        delegated = bool(c.claude and self.owner)
        event_id = 'gp_command_complete'
        c.finish_notices.add(event_id)
        c.send(dict(type='session.thinking.append', delegation_id=None, event_id=event_id,
                    content='Quick Command complete. The microphone is off. Use the entire '
                            'spoken request including corrections. Ignore provisional plans. ' +
                            ('The delegated request is running. Wait for its result.' if delegated else
                             'Answer immediately from the stream if clear. For work requiring tools, '
                             'delegate once now. No preamble or progress narration.')))
        if delegated and not self.stop.is_set():
            # Start once, using the complete request assembled by ClaudeWorker.
            c.seen_delegations[self.owner] = len(c.seen_delegations) + 1
            c.claude.start(self.owner)

    def output(self, frame):
        if not self.released:
            return
        if np.max(np.abs(frame.to_ndarray().astype(np.int32)), initial=0) > 100:
            self.last_audio = time.monotonic()
        super().output(frame)

    async def tick(self, c):
        # The capture thread owns the microphone. Never reconnect it.
        now = time.monotonic()
        # Open the current output before inviting a reply. Otherwise the first
        # words can arrive while PortAudio is still opening the device.
        if not self.released and self.capture_done.is_set():
            self.prepare_mark(c, now)
        if self.released or self.capture_done.is_set():
            await self.speaker.sync()
            now = time.monotonic()
        if not self.released:
            self.release(c, now)
            if not self.released:
                return
        if not self.claude_model:
            self.watch_delegation(c, now)
        if c.chars['output'] != self.output_chars:
            self.output_chars = c.chars['output']
            self.last_caption = now
        if (self.pending or self.action_lock.locked() or (c.estimate and c.estimate.pending)
                or (c.claude and c.claude.task)
                or (not c.claude and (self.gap_since is not None or
                    (self.waiting_since is not None and not self.first_tool)))):
            self.busy_at = now
            self.playback_wait = None
            return
        after = self.busy_at or self.sent_at
        reply = max(self.last_audio or 0, self.last_caption or 0)
        if reply >= after:
            voiced = (self.last_audio or 0) >= after
            if now - reply < (2.3 if voiced else 4):
                self.playback_wait = None
                return
            if self.speaker.failed:
                self.report('blocked', 'Voice output failed. Check your audio device before retrying.')
                c.stop.set()
                return
            if self.speaker.request is not None:
                # Captions and an earlier acknowledgement cannot prove that
                # the final audio reached the current Mac output.
                if not voiced or not self.speaker.drained():
                    if self.playback_wait is None:
                        self.playback_wait = now
                    if now - self.playback_wait < 6:
                        return
                    self.log('speaker.timeout', packets=self.speaker.rendered)
                    self.report('blocked', 'Voice playback incomplete. Check your audio output.')
                    c.stop.set()
                    return
                self.speaker.finished = True
                self.log('speaker.drained', packets=self.speaker.rendered)
            if not self.stop.is_set() and not self.incomplete:
                self.completed = True
                if (self.context_scope and not self.private_turn and unlocked()
                        and quick_context.window(self.driver) == self.context_scope[0]):
                    ref = self.ink_ref or quick_context.reference(c.transcripts['input'], self.point, self.previous)
                    self.turn = quick_context.summary(c.transcripts, self.effects,
                                                       getattr(self.record, 'secret', ''), ref)
                    if self.turn and self.research and self.research.last and self.research.topic.saved:
                        self.turn['_public']=self.research.topic.saved
                    if self.turn and ref:
                        patch = self.patch if ref is self.ink_ref or ref is self.point else self.previous[-1].get('_patch')
                        if patch:
                            self.turn['_patch'] = patch
            self.log('command.completed')
        elif now - after < 18:
            return
        else:
            self.report('blocked', 'No final reply. Check the result before trying again.')
        c.stop.set()

    def close(self):
        if self.reader is not None:
            self.stop.set()
            self.reader.join()
            self.reader = None
        self.lookup = None
        self.packets.clear()
        self.previous = []
        super().close()
