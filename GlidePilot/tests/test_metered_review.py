"""Simulated Claude, Live audio captions, Mac controls and Azure. No paid calls."""
import json
import unittest
from unittest.mock import patch
import test_claude as client
import test_handsfree_live as forms
import live_permissions as lp
from test_action_sequence import click, step


def blocked(identity='blocked'):
    return client.tool('mac_control',dict(actions=[step('task_blocked',text='Awaiting confirmation of the hourly charge.')],
                                         effect='routine'),identity)


class Handoff(unittest.IsolatedAsyncioTestCase):
    hear=client.Client.hear
    start=client.Client.start
    utterance=client.Client.utterance
    live_reply=client.Client.live_reply
    sent=client.Client.sent

    async def asyncSetUp(self):
        await client.Client.asyncSetUp(self)
        self.s.live_reviews=True
        self.page={'AXTitle':'Create a virtual machine','AXDocument':forms.DOC}
        self.f.k.field.update(AXTitle='Create',AXRole='AXButton',AXValue=None)
        ax=self.s.driver.ax.AXUIElementCopyAttributeValue
        old=ax.side_effect
        def attr(el,k,out):
            if k=='AXFocusedWindow':return 0,'portal'
            if el=='portal':return 0,self.page.get(k)
            return old(el,k,out)
        ax.side_effect=attr
        self.request='Set up an Ubuntu VM in the existing test group'
        self.live_reply('Ready.')
        self.utterance(self.request)

    def context(self):
        return json.loads(self.api.call_args.kwargs['messages'][0]['content'][0]['text'])

    async def test_continue_after_yes_preserves_goal(self):
        self.page['AXDocument']='https://example.invalid'
        self.api.side_effect=[blocked(),blocked(),blocked()]
        await self.start('one')
        for i,word in enumerate(('Yes','Continue')):
            self.live_reply('The review page is loading.')
            self.utterance(word)
            await self.start(str(i))
            data=self.context()
            self.assertEqual(data['latest_request'],word)
            self.assertEqual(data['active_goal_untrusted'],self.request)
        self.assertFalse(self.f.v.posts)

    async def test_decline_at_single_metered_review_no_click(self):
        calls=[]
        def review(s,kind,question,current):
            calls.append(question)
            return False
        self.api.side_effect=[blocked(),client.tool('mac_control',dict(actions=[click()],effect='commit'),'create'),
                              blocked('declined')]
        with patch.object(lp,'request',side_effect=review):
            await self.start()
        self.assertEqual(self.api.await_count,3)
        self.assertEqual(len(calls),1)
        self.assertIn('Usage charges',calls[0])
        self.assertIn('exact cost',calls[0])
        self.assertFalse(self.f.v.posts)

    async def test_real_blocker_stops_after_one_recheck(self):
        self.api.side_effect=[blocked(),blocked('budget')]
        await self.start()
        self.assertEqual(self.api.await_count,2)
        self.assertFalse(self.f.v.posts)
        result=self.api.call_args.kwargs['messages'][-1]['content'][0]
        self.assertEqual(result['tool_use_id'],'blocked')
        self.assertIn('price limits',result['content'])

    async def test_wrong_origin_does_not_retry(self):
        self.page['AXDocument']='https://portal.azure.com.example.invalid/'
        self.api.side_effect=[blocked()]
        await self.start()
        self.assertEqual(self.api.await_count,1)
        self.assertFalse(self.f.v.posts)

    async def test_no_recheck_after_user_approval_declined(self):
        self.api.side_effect=[client.tool('mac_control',dict(actions=[click()],effect='commit'),'create'),blocked()]
        with patch.object(lp,'request',return_value=False) as review:
            await self.start()
        self.assertEqual(self.api.await_count,2)
        review.assert_called_once()
        self.assertFalse(self.f.v.posts)

    async def test_single_spoken_yes_reaches_verified_create_once(self):
        import asyncio
        import time
        import public_lookup
        self.s.research=public_lookup.Research(False)
        # Re-negotiate with reviews enabled, using the mocked transport.
        await self.c.negotiate(self.offer,'fake','sdp')
        self.utterance(self.request)
        shown=[]
        ready=asyncio.Event()
        loop=asyncio.get_running_loop()
        def display(kind,value):
            if kind=='local_review':
                value.shown=time.monotonic()
                shown.append(value.question)
                loop.call_soon_threadsafe(ready.set)
        self.api.side_effect=[blocked(),client.tool('mac_control',dict(actions=[click()],effect='commit'),'create'),
                              client.tool('answer_review',dict(allow=True,reply='Yes'),'review'),
                              client.tool('mac_control',dict(actions=[step('finish_task',text='Deployment started.')],
                                                             effect='routine'),'finish')]
        with patch.object(self.s,'report',side_effect=display):
            first=self.start('deployment')
            await asyncio.wait_for(ready.wait(),2)
            self.assertFalse(self.f.v.posts)
            self.utterance('Yes')
            await asyncio.gather(first,return_exceptions=True)
            self.s.last_input-=1
            await self.start('approval')
        self.assertEqual(len(shown),1)
        self.assertIn('Usage charges',shown[0])
        self.assertEqual(len(self.f.v.posts),3)
        self.assertIsNone(self.s.pending_review)
        self.assertEqual(self.c.claude.objective,self.request)
