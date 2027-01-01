import sys
import unittest
from unittest.mock import Mock, patch

import claude_worker as worker
import test_claude
import test_voice_end
from test_action_sequence import click, step
from test_claude import tool, answer


@unittest.skipUnless(sys.platform=='darwin','macOS permissions')
class MicRefresh(unittest.TestCase):
    def setUp(self):
        from stream_panel import StreamPanel
        self.p=StreamPanel.__new__(StreamPanel)
        self.p.stop=None
        self.p.events=Mock()
        self.device=self.enterContext(patch('AVFoundation.AVCaptureDevice'))
        self.status=self.device.authorizationStatusForMediaType_
        self.ask=self.device.requestAccessForMediaType_completionHandler_

    def test_helper_already_granted(self):
        self.status.side_effect=[0,3]
        self.ask.side_effect=lambda medium,done:done(True)
        self.assertTrue(self.p.ask_mic(starting=True))

    def test_denied_or_late_callback_cannot_start(self):
        self.status.return_value=0
        self.assertFalse(self.p.ask_mic(starting=True))
        self.ask.call_args.args[1](True)
        self.p.events.put.assert_called_once_with(('mic_grant',True))
        self.assertIsNone(self.p.stop)

    def test_grant_must_be_current(self):
        self.status.side_effect=[0,2]
        self.ask.side_effect=lambda medium,done:done(True)
        self.assertFalse(self.p.ask_mic(starting=True))


class Shutdown(unittest.IsolatedAsyncioTestCase):
    setUp=test_voice_end.VoiceEndTests.setUp
    equipment=test_voice_end.VoiceEndTests.equipment
    hear=test_voice_end.VoiceEndTests.hear
    settle=test_voice_end.VoiceEndTests.settle

    async def test_local_and_server_flags_are_independent(self):
        stream,peer,tracks=self.equipment()
        self.c.log=Mock()
        self.c.wait_for_close=unittest.mock.AsyncMock()
        await self.c.shutdown(peer,self.c.channel,tracks)
        self.c.log.assert_any_call('session.verified',closed=True,remote_ack=False)
        self.assertTrue(stream.closed)
        self.assertFalse(self.c.closed)


class Inspections(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=test_claude.Client.asyncSetUp
    start=test_claude.Client.start
    hear=test_claude.Client.hear
    sent=test_claude.Client.sent

    async def test_observe_after_click_preserves_two_actions_not_three(self):
        self.api.side_effect=[tool('mac_control',dict(actions=[action]),str(i))
            for i,action in enumerate([click(),step('observe'),click(),click()])]
        with patch.object(worker,'STEPS',2):
            await self.start()
        self.assertEqual(self.c.claude.inspections,1)
        self.assertEqual(len(self.f.v.posts),6)
        self.assertNotIn('tools',self.api.call_args.kwargs)
        self.assertIn('limit',self.sent()[-1]['content'])

    async def test_observations_alone_do_not_extend_session(self):
        self.api.side_effect=[tool('mac_control',dict(actions=[action]),str(i))
                              for i,action in enumerate([step('observe'),step('magnify','Screen',x=250,y=500)])]+[answer('A window is open.')]
        with patch.object(worker,'STEPS',2):
            await self.start()
        self.assertEqual(self.c.claude.inspections,0)
        self.assertEqual(self.api.await_count,3,self.sent()[-1].get('content'))
        self.assertNotIn('tools',self.api.call_args.kwargs)
