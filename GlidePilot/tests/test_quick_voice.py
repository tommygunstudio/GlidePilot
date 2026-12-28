import threading
import json
from live_api import Call
from types import SimpleNamespace
from display_map import DesktopMap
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
        self.mic = Mock(last=20, packets=80, frames=True, dropped=0, overflows=0)
        self.mic.read.return_value = b'xy'*960
        self.vad = Mock()
        self.vad.is_speech_detected.return_value = True
        self.vad.empty.side_effect = [True]*50 + [False]
        self.source = s = q.CommandSource(Mock(), 1, (0, 'mic'), False, self.report, self.stop)
        s.mic = self.mic
        s.speaker.sync = AsyncMock()
        s.prepare_desktop = Mock()
        s.screen = Mock()
        self.call = Call(s, self.stop, self.report)
        self.call.ready = True
        self.call.deadline = 130
        self.call.channel = Mock(readyState='open')
        self.addCleanup(s.close)
        self.enterContext(patch.object(q,'detector',return_value=self.vad))
        self.unlocked = self.enterContext(patch.object(q,'unlocked',return_value=True))

    def capture(self):
        self.source.prepare()
        self.source.reader.join(2)
        self.assertFalse(self.source.reader.is_alive())
        self.mic.close.assert_called_once()

    def test_stream_during_capture_and_silence_after(self):
        s = self.source
        waiting, proceed = threading.Event(), threading.Event()
        counter = 0
        def read():
            nonlocal counter
            counter += 1
            if counter == 30:
                waiting.set()
                proceed.wait(2)
            return bytes([counter])*1920
        self.mic.read.side_effect = read
        s.prepare()
        try:
            self.assertTrue(waiting.wait(1))
            self.assertEqual(s.pcm(), q.SILENCE)
            s.connected()
            self.assertEqual(s.pcm(), bytes([1])*1920)
            self.mic.close.assert_not_called()
            self.assertFalse(s.capture_done.is_set())
            self.assertFalse(s.released)
        finally:
            proceed.set()
        s.reader.join(2)
        self.assertTrue(s.capture_done.is_set())
        self.mic.open.assert_called_once()
        self.mic.close.assert_called_once()
        self.assertEqual([s.pcm()[0] for _ in range(counter-1)],list(range(2,counter+1)))
        self.assertEqual(s.pcm(), q.SILENCE)

    def test_connection_backlog_is_shorter_and_pitch_is_preserved(self):
        samples = (12000*np.sin(2*np.pi*400*np.arange(192*960)/48000)).astype('<i2')
        s = self.source
        frames = [frame.tobytes() for frame in samples.reshape(-1,960)]
        s.packets.extend(frames)
        s.connected()
        shortened = list(s.packets)
        self.assertLess(len(shortened),175)
        self.assertGreater(len(shortened),145)
        self.assertEqual(shortened[-30:],frames[-30:])
        signal = np.frombuffer(b"".join(shortened[10:60]),'<i2')
        self.assertAlmostEqual(np.argmax(abs(np.fft.rfft(signal))),400,delta=2)
        s.connected()
        self.assertEqual(list(s.packets),shortened)
        self.assertFalse(s.released)

    def test_view_only_short_backlog_preserves_pitch_and_live_tail(self):
        s = self.source
        s.did = DesktopMap(((1,True,(0,0,1000,800)),))
        s.actions = False
        samples = (12000*np.sin(2*np.pi*400*np.arange(90*960)/48000)).astype('<i2')
        frames = [frame.tobytes() for frame in samples.reshape(-1,960)]
        s.packets.extend(frames)
        s.connected()
        self.assertLess(len(s.packets),74)
        self.assertGreater(len(s.packets),59)
        self.assertEqual(list(s.packets)[-14:],frames[-14:])
        wave = np.frombuffer(b''.join(list(s.packets)[8:48]),'<i2')
        self.assertAlmostEqual(np.argmax(abs(np.fft.rfft(wave)))/.8,400,delta=3)
        self.assertFalse(s.released)

    def test_unavailable_tempo_filter_preserves_every_packet(self):
        s = self.source
        frames = [bytes([i])*1920 for i in range(160)]
        s.packets.extend(frames)
        with patch.object(q,'catch_up',side_effect=RuntimeError):
            s.connected()
        self.assertEqual(list(s.packets), frames)
        self.assertFalse(s.released)

    async def test_fast_close_only_after_completion_and_channel_flush(self):
        s, c = self.source, self.call
        ch = SimpleNamespace(bufferedAmount=0)
        with patch('live_api.asyncio.sleep',new_callable=AsyncMock) as wait:
            await c.wait_for_close(ch)
            self.assertEqual(wait.await_count,50)
            wait.reset_mock()
            s.completed = True
            await c.wait_for_close(ch)
            self.assertEqual(wait.await_count,5)
            wait.reset_mock()
            ch.bufferedAmount=16
            await c.wait_for_close(ch)
            self.assertEqual(wait.await_count,50)
            wait.reset_mock()
            c.closed=True
            await c.wait_for_close(ch)
            wait.assert_not_awaited()

    def test_silence_aborts_without_execution(self):
        self.clock.monotonic.side_effect = [20,29]
        self.mic.last=29
        self.capture()
        self.report.assert_called_with('error','No speech detected. Try the shortcut again.')
        self.assertFalse(self.source.capture_done.is_set())
        self.assertTrue(self.stop.is_set())

    def test_incomplete_audio_cannot_unlock(self):
        for prop in ('overflows','dropped','last'):
            self.stop.clear()
            with patch.object(self.mic,prop,1):
                self.source.capture(self.vad)
            self.assertFalse(self.source.capture_done.is_set())
            self.assertTrue(self.stop.is_set())
        self.assertEqual(self.mic.close.call_count,3)

    def test_timeout_does_not_execute_fragment(self):
        self.clock.monotonic.side_effect = [20,20,20,66]
        self.mic.last=66
        self.capture()
        self.assertTrue(self.stop.is_set())
        self.assertFalse(self.source.capture_done.is_set())
        self.assertEqual(self.source.pcm(),q.SILENCE)

    def test_cancel_during_capture(self):
        self.mic.read.side_effect = lambda: self.stop.set() or q.SILENCE
        self.capture()
        self.assertFalse(self.source.capture_done.is_set())

    def test_close_failure_cannot_release(self):
        self.mic.close.side_effect = RuntimeError()
        self.capture()
        self.mic.close.side_effect = None
        self.assertFalse(self.source.capture_done.is_set())
        self.assertTrue(self.stop.is_set())

    def test_lock_before_capture(self):
        self.unlocked.return_value=False
        with self.assertRaisesRegex(q.LiveError,'locked'):
            self.source.prepare()
        self.source.prepare_desktop.assert_not_called()

    def finish(self):
        s=self.source
        s.connected()
        s.capture_done.set()
        self.call.transcripts['input']='show the button'
        s.last_input=19
        s.release(self.call,20)
        self.assertFalse(s.released)
        s.release(self.call,20.3)

    def test_changed_control_target(self):
        self.source.actions=True
        self.source.target=(12,4)
        with patch.object(q,'focus',return_value=(12,5)), self.assertRaises(q.LiveError):
            self.finish()
        self.assertFalse(self.source.released)

    def test_cancelled_or_disconnected_cannot_release(self):
        self.call.closed=True
        self.finish()
        self.assertFalse(self.source.released)
        self.call.closed=False
        self.stop.set()
        self.source.release(self.call,21)
        self.assertFalse(self.source.released)

    def test_no_transcript_blocks(self):
        s=self.source
        s.connected()
        s.capture_done.set()
        s.release(self.call,20)
        with self.assertRaises(q.LiveError):
            s.release(self.call,27)
        self.assertFalse(s.released)

    def message(self,kind,**values):
        self.call.message(json.dumps(dict(type=kind,**values)))
        self.assertIsNone(self.call.error)

    def test_openai_early_and_delayed_tool_discarded(self):
        s=self.source
        self.message('session.delegation.created',delegation=dict(id='old',response_id='r1'))
        item=dict(type='function_call',name='mac_control',call_id='a',arguments='{}')
        e=dict(type='response.output_item.done',item=item,response_id='r1')
        with patch.object(q.DesktopSource,'backend') as dispatch:
            self.message('response.event',delegation_id='old',event=e)
            s.backend(self.call,e)
            dispatch.assert_not_called()
            self.finish()
            self.assertTrue(s.released)
            self.message('response.event',event=e)
            self.message('response.event',delegation_id='old',event=dict(e,response_id='r2'))
            dispatch.assert_not_called()
            self.message('session.delegation.created',delegation=dict(id='new'))
            fresh=dict(e,response_id='r3',item=dict(item,call_id='b'))
            self.message('response.event',delegation_id='new',event=fresh)
            dispatch.assert_called_once_with(self.call,fresh)

    async def test_only_complete_utterance_reaches_claude(self):
        import action_provider
        import claude_worker
        s,c=self.source,self.call
        s.claude_key='sk-ant-'+'f'*32
        s.claude_model=action_provider.OPUS
        s.did=DesktopMap(((1,True,(0,0,1920,1080)),))
        c.deadline=float("inf")
        await c.negotiate(Mock(return_value='ok'),'fake','')
        with patch.object(claude_worker.ClaudeWorker,'run',new_callable=AsyncMock) as run:
            self.message('session.input_transcript.delta',delta='Circle Save')
            self.message('session.delegation.created',delegation=dict(id='one',target='client'))
            self.message('session.output_transcript.delta',delta='Doing it')
            self.assertFalse(c.chars['output'])
            self.assertIsNone(c.claude.task)
            self.message('session.input_transcript.delta',delta=', actually circle Cancel instead')
            self.message('session.delegation.created',delegation=dict(id='two',target='client'))
            self.assertIsNone(c.claude.task)
            s.connected()
            s.capture_done.set()
            s.packets.append(q.SILENCE)
            now=s.last_input
            s.release(c,now)
            self.assertIsNone(s.sent_at)
            s.pcm()
            s.release(c,now+.1)
            s.release(c,now+.35)
            self.assertFalse(s.released)
            s.release(c,now+.6)
            self.assertTrue(s.released)
            await c.claude.task
            self.message('session.delegation.created',delegation=dict(id='one',target='client'))
            run.assert_awaited_once_with('two',False)
            self.assertEqual(c.claude.request,'Circle Save, actually circle Cancel instead')

    def test_no_audio_while_user_is_speaking(self):
        self.source.speaker.feed=Mock()
        self.source.output(Mock())
        self.source.speaker.feed.assert_not_called()

    def test_confirmation_needs_real_delegation(self):
        self.call.claude=Mock()
        self.finish()
        self.call.claude.start.assert_not_called()
        self.call.channel.send.assert_called_once()
        self.assertFalse(self.source.calls)

    def test_standard_live_voice(self):
        options = self.source.session()
        self.assertEqual(options['model'],'gpt-live-1.2')
        self.assertIn('one streamed spoken request', options['instructions'])

    async def step(self,now,done=False):
        self.clock.monotonic.return_value = now
        await self.source.tick(self.call)
        self.assertEqual(self.stop.is_set(),done)
        self.mic.check.assert_not_called()
        self.mic.open.assert_not_called()

    async def test_wait_for_end_of_speech_playback(self):
        self.source.released=True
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
        self.source.released=True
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
        self.source.released=True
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
        self.source.released=True
        self.source.output_chars=1
        self.source.sent_at=51
        await self.step(55)
        await self.step(70,True)

    async def test_prepare_output_only_after_capture_and_before_release(self):
        s = self.source
        s.connected()
        s.last_input = 19
        self.call.transcripts['input'] = 'Show me'
        await self.step(20)
        s.speaker.sync.assert_not_awaited()
        s.capture_done.set()
        s.speaker.sync.side_effect = lambda: self.assertFalse(s.released)
        await self.step(21)
        await self.step(21.3)
        self.assertTrue(s.released)
        self.assertEqual(s.speaker.sync.await_count,2)

    async def test_wait_for_device_even_after_network_audio_stops(self):
        s=self.source
        s.released=True
        s.sent_at=19
        s.speaker.enable(True)
        s.last_audio=20
        s.speaker.drained=Mock(return_value=False)
        await self.step(23)
        await self.step(26)
        s.speaker.drained.return_value=True
        await self.step(26.1,True)
        self.assertTrue(s.speaker.finished)
        stream=s.speaker.stream=Mock()
        s.close()
        stream.stop.assert_called_once()
        stream.close.assert_called_once()

    async def test_caption_without_audio_is_not_playback(self):
        s=self.source
        s.released=True
        s.sent_at=19
        s.speaker.enable(True)
        self.call.chars['output']=30
        await self.step(20)
        await self.step(25)
        await self.step(31.1,True)
        self.assertFalse(s.speaker.finished)
        self.report.assert_called_with('blocked','Voice playback incomplete. Check your audio output.')

    async def test_late_audio_after_captions(self):
        s=self.source
        s.released=True
        s.sent_at=19
        s.speaker.enable(True)
        self.call.chars['output']=30
        await self.step(20)
        await self.step(25)
        s.last_audio=28
        s.speaker.drained=Mock(return_value=True)
        await self.step(29)
        await self.step(30.5,True)
        self.assertTrue(s.speaker.finished)

    def test_skip_only_terminal_silence_after_capture(self):
        voice = b'xy'*960
        self.mic.read.side_effect = [voice]*25+[q.SILENCE]*50
        self.capture()
        self.assertTrue(self.source.capture_done.is_set())
        self.assertEqual(list(self.source.packets),[voice]*25)

    def test_never_remove_quiet_pause_before_last_word(self):
        voice = b'xy'*960
        self.mic.read.side_effect = [voice]+[q.SILENCE]*48+[voice]*25
        self.capture()
        self.assertEqual(list(self.source.packets),[voice]+[q.SILENCE]*48+[voice]*2)

    async def test_natural_reply_creates_only_a_short_turn(self):
        s=self.source
        s.released=True
        s.sent_at=19
        s.context_scope=((1,2),False)
        s.record=Mock(secret='private')
        self.call.transcripts.update(input='Show a circle',output='Here it is.')
        self.call.chars['output']=11
        s.note_result('observe','observed')
        s.note_result('circle','verified')
        await self.step(20)
        self.assertIsNone(s.turn)
        with patch('quick_context.window',return_value=(1,2)):
            await self.step(25,True)
        self.assertTrue(s.completed)
        self.assertEqual(s.turn,dict(request='Show a circle',reply='Here it is.',actions=['circle']))

    async def test_blocked_result_does_not_become_a_success(self):
        s=self.source
        s.released=True
        s.sent_at=19
        s.note_result('click','blocked')
        self.call.chars['output']=22
        await self.step(20)
        await self.step(25,True)
        self.assertFalse(s.completed)
        self.assertIsNone(s.turn)
