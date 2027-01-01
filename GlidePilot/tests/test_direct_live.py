"""Synthetic Mac and fake providers. No microphone, network, cloud or real input."""
import time
import unittest
from unittest.mock import Mock, patch

import live_permissions as lp
import test_claude as client
import test_handsfree_live as forms
import test_metered_review as meter
from test_action_sequence import click, step
from window_recording import Review


class DirectActions(unittest.IsolatedAsyncioTestCase):
    setUp=forms.Portal.setUp
    request=forms.Portal.request
    tool=forms.Portal.tool

    async def asyncSetUp(self):
        await forms.Portal.asyncSetUp(self)
        self.s.enable_mac_live()
        self.ask=self.enterContext(patch.object(lp,'request',return_value=False))
        self.addCleanup(self.ask.assert_not_called)
        self.addCleanup(self.s.review_check.assert_not_called)

    async def test_openai_create_without_declaring_or_reviewing(self):
        await self.tool('mac_control',dict(actions=[click()]))
        self.assertEqual(len(self.t.f.v.posts),3)
        self.assertIsNone(self.s.pending_review)

    async def test_multiple_visible_steps_one_request_no_review(self):
        await self.request('Finish creating the test VM')
        for label in ('Review + create','Create','Confirm'):
            self.field['AXTitle']=label
            outcome=await self.t.f.run_plan(click())
            self.assertEqual(outcome['status'],'delivered',outcome)
        self.assertEqual(len(self.t.f.v.posts),9)
        self.assertIsNone(self.s.pending_review)

    async def test_dispatch_still_checks_mac_permissions(self):
        with patch.object(self.s.driver,'input_allowed',return_value=False):
            await self.tool('mac_control',dict(actions=[click()]))
        self.assertFalse(self.t.f.v.posts)

    async def test_no_action_classifier_or_timer(self):
        for label in ('Next','Review + create','Create','Delete','Pay now','Send'):
            self.field['AXTitle']=label
            for action in (click(),step('activate_control',text=label)):
                self.assertTrue(lp.permit(self.s,action,lambda:True,control='field'))
        self.assertFalse(lp.permit(self.s,click(),lambda:False))
        self.assertIsNone(self.s.pending_review)

    async def test_local_actions_still_honor_cancellation(self):
        self.assertFalse(lp.local_review(self.s,'draft',None,{},lambda:True))
        for kind in ('record','record_display'):
            self.assertTrue(lp.local_review(self.s,kind,None,{},lambda:True))
            self.assertFalse(lp.local_review(self.s,kind,None,{},lambda:False))

    async def test_only_continuous_control(self):
        for attr,value in [('actions',False),('one_shot',True),('goals_only',True)]:
            with patch.object(self.s,attr,value,create=True):
                self.s.enable_mac_live()
                self.assertFalse(lp.direct_control(self.s))

    async def test_both_providers_get_direct_tools(self):
        for model in (None,client.provider.SONNET):
            self.s.claude_model=model
            self.s.claude_key=client.KEY
            session=self.s.session()
            worker=self.s.claude_options if model else session['delegation']['responses']
            tools={t['name']:t for t in worker['tools']}
            self.assertNotIn('effect',tools['mac_control']['parameters']['properties'])
            self.assertIn('ignore_turn',tools)
            self.assertIn('end_live',tools)
            self.assertIn('Respect refusals',worker['instructions'])
            self.assertNotIn('Require local confirmation',worker['instructions'])
            self.assertNotIn('must confirm in GlidePilot',session['instructions'])


class ClaudeDirect(unittest.IsolatedAsyncioTestCase):
    hear=client.Client.hear
    start=client.Client.start
    utterance=client.Client.utterance
    live_reply=client.Client.live_reply
    sent=client.Client.sent

    async def asyncSetUp(self):
        await meter.Handoff.asyncSetUp(self)
        self.s.enable_mac_live()
        self.s.session()
        self.ask=self.enterContext(patch.object(lp,'request',return_value=False))
        self.addCleanup(self.ask.assert_not_called)

    async def test_metered_task_recovers_without_requesting_another_yes(self):
        self.api.side_effect=[meter.blocked(),client.tool('mac_control',dict(actions=[click()]),'create'),
                              client.tool('mac_control',dict(actions=[step('finish_task',text='Deployment started.')]),'done')]
        await self.start('deployment')
        self.assertEqual(len(self.f.v.posts),3)
        self.assertIsNone(self.s.pending_review)
        self.assertEqual(self.api.await_count,3)
        self.assertNotIn('local spoken review',str(self.api.call_args_list[1]))

    async def test_unresolved_budget_never_generates_a_click(self):
        self.api.side_effect=[meter.blocked(),meter.blocked('budget')]
        await self.start()
        self.assertEqual(self.api.await_count,2)
        self.assertFalse(self.f.v.posts)
        self.assertIn('price limits',self.api.call_args.kwargs['messages'][-1]['content'][0]['content'])

    async def test_privacy_question_audio_and_caption_not_swallowed(self):
        c,s=self.c,self.s
        review=Review('public_search','example')
        review.question='Allow this public search?'
        review.voice=True
        review.shown=time.monotonic()
        p=lp.Pending(review,s.input_turn,review.shown+30,None)
        s.pending_review=p
        c.ready=True
        self.enterContext(patch.object(c.claude,'task',True))
        self.enterContext(patch.object(c.claude,'active',s.input_turn))
        self.enterContext(patch.object(c.claude,'request','Look it up'))
        self.assertTrue(c.waiting_for_result())
        with patch.object(c,'send') as send:
            c.check_attention(review.shown+.01)
            c.check_attention(review.shown+.02)
            send.assert_called_once()
        self.assertFalse(c.waiting_for_result())
        with patch.object(c,'claude',None),patch.object(s,'research',Mock(busy_turn=s.input_turn)):
            self.assertFalse(c.waiting_for_result())
            p.answer_turn=s.input_turn+1
            c.source.research.topic.words='Look this up'
            self.assertTrue(c.waiting_for_result())
            p.answer_turn=None
        self.live_reply(review.question)
        self.assertIn(review.question,c.transcripts['output'])
        s.output=Mock()
        class Frames:
            number=0
            async def recv(self):
                self.number+=1
                if self.number==51:review.answer(False)
                if self.number==52:s.stop.set()
                return self.number
        await c.drain(Frames())
        self.assertEqual([a.args[0] for a in s.output.call_args_list],list(range(1,51)))
        self.assertTrue(c.waiting_for_result())
