"""Session privacy controls with simulated Live events. No device or paid API."""
import asyncio
import json
import time
import unittest
from unittest.mock import Mock, AsyncMock, call

from live_api import LiveError, Track
import test_visual_loop


class VoiceEndTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.v = test_visual_loop.Visual()
        self.v.setUp()
        self.c, self.s = self.v.c, self.v.s
        self.addCleanup(self.s.close)

    def hear(self, *deltas, role='input'):
        for delta in deltas:
            self.c.message(json.dumps(dict(type=f'session.{role}_transcript.delta', delta=delta)))
        self.assertIsNone(self.c.error)

    def settle(self):
        self.c.check_voice_end(time.monotonic()+3)

    async def test_no_delegation_or_cooperation_required(self):
        async with self.s.action_lock:
            self.hear(' End', ' and', ' mute')
            self.assertFalse(self.c.stop.is_set())
            self.hear("I can't end sharing or mute from here", role='output')
            self.assertEqual(self.c.transcripts['output'],'')
            self.settle()
            self.settle()
            self.assertTrue(self.c.stop.is_set() and self.s.cancel.is_set())
            self.assertEqual(self.c.report.call_args_list.count(call('ending',True)),1)
            self.assertNotIn(call('shutdown',True),self.c.report.call_args_list)
            self.assertFalse(self.v.posts)
            self.c.channel.send.assert_not_called()

    def test_stop_recording_negation_and_media_are_distinct(self):
        self.hear('End and mute',role='output')
        self.settle()
        self.assertFalse(self.c.stop.is_set())
        for phrase in (('Stop',),('Stop',' recording'),("Don't",' end and mute'),
                       ('Mute',' the tab'),('Mute my mic',' but keep sharing'),
                       ('Fix the',' end and mute',' problem'),('End and mute',' is broken'),
                       ('Type ','x'*600,' end and mute'),('Write this: ',' '*160,'End and mute')):
            with self.subTest(phrase=phrase):
                self.s.last_input=time.monotonic()-4
                self.hear(*phrase)
                self.settle()
                self.assertFalse(self.c.stop.is_set())

    def test_paused_negation_with_reply_and_delegation(self):
        self.hear("Please don't")
        self.s.last_input=time.monotonic()-1.6
        self.hear('Sure',role='output')
        self.c.message(json.dumps(dict(type='session.delegation.created',delegation=dict(id='x'))))
        self.hear(' mute')
        self.settle()
        self.assertFalse(self.c.stop.is_set())

    def test_view_only_standalone_mute_waits_for_quiet(self):
        self.s.actions=False
        self.s.goal=None
        self.hear('Mute')
        self.c.check_voice_end(self.c.voice_end.due-.01)
        self.assertFalse(self.c.stop.is_set())
        self.settle()
        self.assertTrue(self.c.stop.is_set())

    async def test_no_audio_of_premature_success(self):
        self.hear('Stop sharing')
        self.s.output=Mock()
        async def recv():
            self.settle()
            return object()
        await self.c.drain(Mock(recv=recv))
        self.s.output.assert_not_called()

    def equipment(self):
        self.hear('End sharing and mute my mic')
        self.settle()
        tracks=[Track(self.c,k) for k in ('audio','video')]
        stream=self.s.mic.stream=Mock(closed=False)
        stream.close.side_effect=lambda **kw:setattr(stream,'closed',True)
        peer=Mock(connectionState='connected')
        async def close():
            self.assertNotIn(call('shutdown',True),self.c.report.call_args_list)
            peer.connectionState='closed'
        peer.close=AsyncMock(side_effect=close)
        return stream,peer,tracks

    async def test_verify_after_mic_tracks_and_peer_even_if_ack_is_early(self):
        stream,peer,tracks=self.equipment()
        self.c.message('{"type":"session.closed"}')
        self.assertNotIn(call('shutdown',True),self.c.report.call_args_list)
        await self.c.shutdown(peer,self.c.channel,tracks)
        stream.close.assert_called_once_with(ignore_errors=False)
        self.assertIsNone(self.s.mic.stream)
        self.assertTrue(all(t.readyState=='ended' for t in tracks))
        self.assertEqual(peer.connectionState,'closed')
        self.c.report.assert_called_with('shutdown',True)

    async def test_no_remote_ack_local_media_still_closed(self):
        stream,peer,tracks=self.equipment()
        self.c.wait_for_close=AsyncMock()
        await self.c.shutdown(peer,self.c.channel,tracks)
        self.assertEqual(json.loads(self.c.channel.send.call_args.args[0]),{'type':'session.close'})
        self.assertFalse(self.c.closed)
        self.assertTrue(stream.closed)
        peer.close.assert_awaited_once()
        self.c.report.assert_called_with('shutdown',True)

    async def failed(self,peer,tracks):
        self.c.closed=True
        with self.assertRaises(LiveError):
            await self.c.shutdown(peer,self.c.channel,tracks)
        self.c.report.assert_called_with('shutdown',False)
        self.assertNotIn(call('shutdown',True),self.c.report.call_args_list)
        peer.close.assert_awaited_once()

    async def test_failed_mic_close_still_disconnects_peer(self):
        stream,peer,tracks=self.equipment()
        stream.close.side_effect=OSError()
        await self.failed(peer,tracks)
        self.assertTrue(self.s.mic.close_failed)

    async def test_silent_mic_failure_never_reports_success(self):
        stream,peer,tracks=self.equipment()
        stream.close.side_effect=None
        await self.failed(peer,tracks)

    async def test_peer_still_connected_never_reports_success(self):
        stream,peer,tracks=self.equipment()
        peer.close.side_effect=None
        await self.failed(peer,tracks)
        self.assertTrue(stream.closed)
