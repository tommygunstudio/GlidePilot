"""Optional playback of the incoming Live audio track. Never opens an input."""
import asyncio
import time
from collections import deque
from contextlib import suppress
import local_flags

import numpy as np
from av import AudioResampler

from diagnostics import recorder
import host

PREFERENCE = host.DATA / 'spoken-responses.txt'


def enabled():
    return local_flags.enabled(PREFERENCE)


def save(on):
    local_flags.save(PREFERENCE, on)


class ReplyAudio:
    """Tk changes the request, the session loop owns the stream, PortAudio pulls PCM."""
    def __init__(self, stop, report):
        self.stop, self.report = stop, report
        self.log = recorder(report)
        self.request = self.playing = None
        self.stream = self.converter = None
        self.epoch = 0
        # Only one-shot commands can refresh output with the mic closed.
        self.refresh_output = None
        self.finished = False
        self.meter = (0., 0.)
        self.failed = False
        self.queued = self.rendered = 0
        self.play_until = 0.0

    def interrupt(self):
        """Drop queued output and any partial audio without reopening the device."""
        self.epoch += 1
        self.meter = (0., 0.)

    def enable(self, on):
        # A new identity invalidates both queued packets and partial callback
        # buffers immediately, even if off/on occurs between two session ticks.
        self.request = object() if on else None
        self.failed = False

    def _open(self, request):
        import sounddevice as sd
        if self.refresh_output:
            self.refresh_output(sd)
        info = sd.query_devices(kind='output')
        rate = int(info['default_samplerate'])
        self.rate = rate
        channels = min(2, info['max_output_channels'])
        if rate <= 0 or channels < 1:
            raise ValueError('No audio output')
        # Keep normal conversation latency low. Allow a short burst for a
        # one-shot reply when a Bluetooth output is starting up.
        packets = deque(maxlen=300 if self.refresh_output else 10)
        self.queued = self.rendered = 0
        self.play_until = 0.0
        serial = 0
        latency = 0.0
        tail = None
        epoch = self.epoch

        def render(out, frames, timing, status):
            nonlocal tail, epoch, serial
            if epoch != self.epoch:
                epoch = self.epoch
                tail = None
            out.fill(0)
            if request is not self.request or self.stop.is_set():
                return
            pos = 0
            while pos < frames:
                if tail is None or not len(tail):
                    try:
                        packet_epoch, packet, serial = packets.popleft()
                        if packet_epoch != epoch:
                            continue
                        tail = packet
                    except IndexError:
                        break
                n = min(frames-pos, len(tail))
                out[pos:pos+n] = tail[:n, None]
                tail = tail[n:]
                pos += n
                if serial and not len(tail):
                    # Only publish completion after the last partial callback
                    # buffer. DAC time is in PortAudio's own clock domain.
                    delay = latency
                    if timing is not None:
                        delay = max(delay, timing.outputBufferDacTime - timing.currentTime)
                    self.play_until = time.monotonic() + delay + pos/rate + .10
                    self.rendered = serial

            if self.refresh_output and pos:
                # Sample the actual device callback, including partial packets.
                peak = max(int(out[:pos, 0].max()), -int(out[:pos, 0].min()))
                if peak > 100:
                    self.meter = (time.monotonic(), peak / 32768)

        self.packets = packets
        self.converter = AudioResampler(format='s16', layout='mono', rate=rate)
        self.stream = sd.OutputStream(device=info.get('index'), samplerate=rate, channels=channels,
                                      dtype='int16', latency='high' if self.refresh_output else 'low',
                                      callback=render)
        if isinstance(self.stream.latency, (float, int)):
            latency = max(0., self.stream.latency)
        self.stream.start()

    def close(self):
        self.playing = self.converter = None
        stream, self.stream = self.stream, None
        if stream is not None:
            # Only natural completion gets a graceful PortAudio stop. Mute,
            # interruption, errors and explicit cancellation stay immediate.
            if self.finished:
                with suppress(Exception):
                    stream.stop()
            with suppress(Exception):
                stream.close()
            self.log("speaker.closed")
        self.packets = None

    def _failed(self, request, exc):
        self.log('speaker.error', exc=exc)
        if self.request is request:
            self.enable(False)
            self.failed = True
            self.report('speaker_error', None)

    async def sync(self):
        request = self.request
        if request is self.playing:
            if request is not None:
                try:
                    if not self.stream.active:
                        raise RuntimeError('Output stopped')
                except Exception as exc:
                    self._failed(request, exc)
            return
        if self.stream is not None:
            await asyncio.to_thread(self.close)
        if request is None or self.stop.is_set() or self.request is not request:
            return
        try:
            try:
                await asyncio.to_thread(self._open, request)
            except Exception:
                if not self.refresh_output:
                    raise
                # A headset can still be switching from hands-free to stereo.
                await asyncio.to_thread(self.close)
                await asyncio.sleep(.35)
                if self.stop.is_set() or self.request is not request:
                    return
                await asyncio.to_thread(self._open, request)
            self.playing = request
            self.log("speaker.open",rate=self.rate)
        except Exception as exc:
            await asyncio.to_thread(self.close)
            self._failed(request, exc)

    def feed(self, frame):
        request = self.playing
        if request is None or request is not self.request or self.stop.is_set():
            return
        try:
            for packet in self.converter.resample(frame):
                data = packet.to_ndarray().reshape(-1)
                serial = 0
                if self.refresh_output:
                    if len(self.packets) == self.packets.maxlen:
                        raise RuntimeError('Audio output stalled')
                    # WebRTC sends silence continuously. Track only packets
                    # containing sound, not an ever-moving empty-queue target.
                    if np.max(data, initial=0) > 100 or np.min(data, initial=0) < -100:
                        self.queued += 1
                        serial = self.queued
                self.packets.append((self.epoch, data, serial))
        except Exception as exc:
            # A playback problem must never disconnect voice input or captions.
            self._failed(request, exc)

    def drained(self):
        """The most recent voiced packet reached its scheduled playback time."""
        return (self.queued > 0 and self.rendered == self.queued
                and time.monotonic() >= self.play_until)
