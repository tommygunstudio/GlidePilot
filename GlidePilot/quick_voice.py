"""One spoken request. Only Live interprets the words and generates speech."""
from collections import deque
from pathlib import Path
import time

import numpy as np

from live_api import LiveError
from live_desktop import DesktopSource
from proactive_actions import unlocked
from visual_loop import focus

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


def capture(mic, stop, report, vad):
    """Return a complete utterance or nothing. Close input before any network work."""
    packets = deque()
    pending = np.empty(0, dtype=np.float32)
    heard = False
    try:
        mic.open()
        if stop.is_set():
            return deque()
        report('status', 'Listening')
        start = time.monotonic()
        while not stop.is_set():
            now = time.monotonic()
            if now - mic.last > 3 or mic.dropped or mic.overflows:
                raise LiveError('Audio interrupted. Command discarded.')
            if not heard and now - start >= 8:
                raise LiveError('No speech detected. Try the shortcut again.')
            if now - start >= 45 or len(packets) >= 2250:
                raise LiveError('Command too long. Nothing sent. Use Start for ongoing Live.')
            if not mic.frames:
                stop.wait(.005)
                continue
            packet = mic.read()
            packets.append(packet)
            samples = np.frombuffer(packet, '<i2').reshape(-1, 3).mean(axis=1, dtype=np.float32)
            pending = np.concatenate((pending, samples / 32768))
            while len(pending) >= 512:
                vad.accept_waveform(pending[:512])
                pending = pending[512:]
                heard = heard or vad.is_speech_detected()
                if not vad.empty():
                    # Remove only part of the detector's trailing second of silence.
                    for _ in range(min(len(packets), 32)):
                        packets.pop()
                    return packets
            if not heard and len(packets) > 30:
                packets.popleft()
        return deque()
    finally:
        mic.close()


class CommandSource(DesktopSource):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.packets = deque()
        self.send_at = self.sent_at = self.last_audio = self.last_caption = None
        self.busy_at = None
        self.output_chars = 0
        self.target = None

    def prepare(self):
        if self.actions:
            self.target = focus(self.driver)
        self.packets = capture(self.mic, self.stop, self.report, detector())
        if self.stop.is_set():
            return
        self.check_target()
        self.log('command.captured', packets=len(self.packets))
        self.report('status', 'Working')
        self.prepare_desktop()
        self.screen.get()  # preflight before billing

    def check_target(self):
        if not unlocked() or (self.actions and focus(self.driver) != self.target):
            raise LiveError('The active window changed or the Mac locked. Command discarded.')

    def session(self):
        options = super().session()
        options['instructions'] += (
            ' Quick Command mode. Wait for one recorded spoken request. No greeting, '
            'acknowledgment or invitation to continue. The microphone is already off. '
            'Follow the normal delegation and safety rules. If unclear, explain briefly '
            'without acting. Give a short spoken answer after the work is verified.')
        return options

    def connected(self):
        # Allow video to start before sending the beginning of the request.
        self.send_at = time.monotonic() + .35

    def pcm(self):
        if self.stop.is_set() or self.send_at is None or time.monotonic() < self.send_at:
            return SILENCE
        if not self.packets:
            return SILENCE
        packet = self.packets.popleft()
        if not self.packets:
            self.sent_at = time.monotonic()
        return packet

    def output(self, frame):
        # WebRTC also delivers silent frames. Wait for actual audio to drain.
        if np.max(np.abs(frame.to_ndarray().astype(np.int32)), initial=0) > 100:
            self.last_audio = time.monotonic()
        super().output(frame)

    async def tick(self, c):
        # Never call Mic.check here. Live normally reconnects a stalled microphone.
        now = time.monotonic()
        if self.send_at is not None and now < self.send_at:
            self.check_target()
        if not self.claude_model:
            self.watch_delegation(c, now)
        await self.speaker.sync()
        if c.chars['output'] != self.output_chars:
            self.output_chars = c.chars['output']
            self.last_caption = now
        if self.sent_at is None:
            return
        if (self.pending or self.action_lock.locked() or (c.estimate and c.estimate.pending)
                or (c.claude and c.claude.task)
                or (not c.claude and (self.gap_since is not None or
                    (self.waiting_since is not None and not self.first_tool)))):
            self.busy_at = now
            return
        after = self.busy_at or self.sent_at
        reply = max(self.last_audio or 0, self.last_caption or 0)
        if reply >= after:
            if now - reply < (2.3 if (self.last_audio or 0) >= after else 4):
                return
            self.log('command.completed')
        elif now - after < 18:
            return
        else:
            self.report('blocked', 'No final reply. Check the result before trying again.')
        c.stop.set()

    def close(self):
        self.packets.clear()
        super().close()
