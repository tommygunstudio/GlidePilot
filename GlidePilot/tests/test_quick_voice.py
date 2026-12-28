import threading
from collections import deque
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, AsyncMock, patch

import numpy as np
import quick_voice as q


class OneCommand(IsolatedAsyncioTestCase):
    def setUp(self):
        self.clock = self.enterContext(patch('quick_voice.time', Mock()))
        self.clock.monotonic.return_value = 20
        self.report = Mock()
        self.stop = threading.Event()
        self.mic = Mock(last=20, frames=True, dropped=0, overflows=0)
        self.mic.read.return_value = b'xy'*960
        self.vad = Mock()
        self.vad.is_speech_detected.return_value = True
        self.vad.empty.side_effect = [True]*50 + [False]
        self.source = s = q.CommandSource(Mock(), 1, (0, 'mic'), False, self.report, self.stop)
        s.mic = self.mic
        s.speaker.sync = AsyncMock()
        s.prepare_desktop = Mock()
        s.screen = Mock()
        self.call = SimpleNamespace(stop=self.stop, chars={'output':0}, estimate=None, claude=None)
        self.enterContext(patch.object(q,'detector',return_value=self.vad))
        self.unlocked = self.enterContext(patch.object(q,'unlocked',return_value=True))

    def test_capture_once_then_only_silence(self):
        s = self.source
        s.prepare_desktop.side_effect = lambda: self.mic.close.assert_called_once()
        s.prepare()
        self.assertTrue(s.packets)
        self.assertEqual(s.pcm(),q.SILENCE)
        s.connected()
        self.assertEqual(s.pcm(),q.SILENCE)
        self.clock.monotonic.return_value = 21
        count = len(s.packets)
        for _ in range(count):
            self.assertEqual(s.pcm(), b'xy'*960)
        self.assertEqual(s.sent_at,21)
        self.assertEqual(s.pcm(),q.SILENCE)
        self.mic.open.assert_called_once()

    def test_silence_aborts_before_capture_or_api(self):
        self.clock.monotonic.side_effect = [20,29]
        self.mic.last=29
        with self.assertRaisesRegex(q.LiveError,'No speech'):
            self.source.prepare()
        self.mic.close.assert_called_once()
        self.source.prepare_desktop.assert_not_called()

    def test_incomplete_audio_discarded(self):
        for prop in ('overflows','dropped','last'):
            with patch.object(self.mic,prop,1), self.assertRaisesRegex(q.LiveError,'interrupted'):
                self.source.prepare()
        self.assertEqual(self.mic.close.call_count,3)
        self.source.prepare_desktop.assert_not_called()

    def test_timeout_does_not_execute_fragment(self):
        self.clock.monotonic.side_effect = [20,20,20,66]
        self.mic.last=66
        with self.assertRaisesRegex(q.LiveError,'too long'):
            self.source.prepare()
        self.assertFalse(self.source.packets)
        self.mic.close.assert_called_once()

    def test_cancel_during_capture(self):
        self.mic.read.side_effect = lambda: self.stop.set() or q.SILENCE
        self.source.prepare()
        self.mic.close.assert_called_once()
        self.source.prepare_desktop.assert_not_called()

    def test_lock_during_capture(self):
        self.unlocked.return_value=False
        with self.assertRaisesRegex(q.LiveError,'locked'):
            self.source.prepare()
        self.source.prepare_desktop.assert_not_called()

    def test_changed_control_target(self):
        self.source.actions=True
        with patch.object(q,'focus',side_effect=[(12,4),(12,5)]), self.assertRaises(q.LiveError):
            self.source.prepare()
        self.source.prepare_desktop.assert_not_called()

    def test_standard_live_voice(self):
        options = self.source.session()
        self.assertEqual(options['model'],'gpt-live-1.2')
        self.assertIn('one recorded spoken request', options['instructions'])

    async def step(self,now,done=False):
        self.clock.monotonic.return_value = now
        await self.source.tick(self.call)
        self.assertEqual(self.stop.is_set(),done)
        self.mic.check.assert_not_called()
        self.mic.open.assert_not_called()

    async def test_wait_for_end_of_speech_playback(self):
        self.source.sent_at=19
        self.call.chars['output']=10
        await self.step(20)
        frame=Mock()
        frame.to_ndarray.return_value=np.array([0,1300],dtype=np.int16)
        self.clock.monotonic.return_value=23
        self.source.output(frame)
        frame.to_ndarray.return_value=np.array([0,0],dtype=np.int16)
        await self.step(24)
        self.source.output(frame)
        await self.step(25.4,True)

    async def test_await_claude_and_final_answer(self):
        self.source.sent_at=19
        self.call.claude=Mock()
        self.source.claude_model='model'
        self.call.chars['output']=10
        await self.step(20)
        await self.step(45)
        self.call.claude.task=None
        await self.step(46)
        self.call.chars['output']=21
        await self.step(47)
        await self.step(51.1,True)

    async def test_do_not_cut_off_openai_tools(self):
        self.source.sent_at=19
        self.source.pending['tool']=1
        await self.step(45)
        self.source.pending.clear()
        self.call.estimate=SimpleNamespace(pending={'abc'})
        await self.step(70)
        self.call.estimate.pending.clear()
        await self.step(71)
        await self.step(89,True)
        self.report.assert_called_with('blocked','No final reply. Check the result before trying again.')

    async def test_wait_for_entire_clip(self):
        self.call.chars['output']=1
        await self.step(20)
        await self.step(50)
        self.source.sent_at=51
        await self.step(55)
        await self.step(70,True)
