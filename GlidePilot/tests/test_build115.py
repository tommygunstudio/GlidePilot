"""Regression replays. The desktop, speech packets and API replies are all synthetic."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import diagnostics
import goal_context
import public_lookup
import test_claude
import test_goal_context
import test_public_lookup
from test_action_sequence import step, key, click
from test_claude import answer, tool


def wheel():
    return dict(step('scroll','Screen',x=250,y=500),delta=-2)


class Dispatch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.t=t=test_goal_context.Ownership()
        t.setUp()
        self.addCleanup(t.s.close)

    async def request(self,words):
        t=self.t
        t.speech(words)
        t.delegate()
        await t.f.run_plan(step('observe'))

    def moving(self):
        v=self.t.f.v
        def post(_,event):
            v.posts.append(event)
            if not len(v.posts)%2:
                v.image.paste(('red','blue','green')[len(v.posts)//2-1],(0,0,*v.image.size))
        self.t.d.q.CGEventPost.side_effect=post

    async def test_two_scrolls_then_changed_pixels_then_quit(self):
        t=self.t
        self.moving()
        await self.request('Check the settings')
        with patch('mac_actions.same_patch',side_effect=[True,True,False]):
            out=await t.f.run_plan(wheel(),wheel(),wheel())
        self.assertIn('2/3 steps completed',out['result'])
        self.assertNotIn('Partial effects',out['result'])
        self.assertFalse(t.s.goal.unresolved)
        self.assertEqual(t.d.q.CGEventCreateScrollWheelEvent.call_count,2)
        await self.request("Why aren't you checking these things?")
        await self.request('Quit the app')
        self.assertEqual((await t.f.run_plan(key('cmd+q')))['status'],'delivered')
        self.assertEqual(t.f.k.steps(),['cmd+q'])

    async def test_refresh_scrolling_window_instead_of_comparing_old_pixels(self):
        self.moving()
        await self.request('Scroll down')
        out=await self.t.f.run_plan(wheel(),wheel(),wheel())
        self.assertEqual(out['status'],'delivered',out)
        self.assertEqual(self.t.d.q.CGEventCreateScrollWheelEvent.call_count,3)

    async def test_no_progress_is_a_read_result_not_a_lock(self):
        await self.request('Scroll down')
        out=await self.t.f.run_plan(wheel(),wheel(),wheel())
        self.assertIn('No further scroll progress',out['result'])
        self.assertEqual(self.t.d.q.CGEventCreateScrollWheelEvent.call_count,1)
        self.assertFalse(self.t.s.goal.unresolved)
        await self.request('Click the other button')
        self.assertEqual((await self.t.f.run_plan(click()))['status'],'delivered')

    async def test_lost_write_scoped_to_operation_even_after_independent_success(self):
        t=self.t
        await self.request('Type a note')
        def lost(*a):
            t.speech("What's the status?")
            return 'Delivered stale private result'
        with patch.object(t.s.controls,'run',side_effect=lost):
            t.f.send(step('type',text='example'))
            await asyncio.gather(*list(t.c.work))
        self.assertTrue(t.s.goal.unresolved)
        await self.request('Open settings')
        self.assertEqual((await t.f.run_plan(key('cmd+,')))['status'],'delivered')
        self.assertFalse(t.s.goal.uncertain_now)
        await self.request('Try again')
        with patch.object(t.s.controls,'run') as driver:
            out=await t.f.run_plan(step('type',text='example'))
            driver.assert_not_called()
            self.assertEqual(out['status'],'blocked')
        self.assertEqual(t.f.k.steps(),['cmd+comma'])

    async def test_unconfirmed_submit_does_not_block_a_different_window(self):
        await self.request('Send the draft')
        g,v=self.t.s.goal,self.t.s.view
        g.reserve(key('enter'),v,1)
        self.assertTrue(g.repeated(key('return'),v))
        self.assertTrue(g.repeated(dict(kind='keyboard',steps=[key('enter')]),v))
        self.assertFalse(g.repeated(key('cmd+q'),v))
        self.assertFalse(g.repeated(key('enter'),Mock(keyboard=(101,(22,(0,0,800,650))))))

    async def test_real_early_returns_count_once_per_tool_without_details(self):
        folder=self.enterContext(tempfile.TemporaryDirectory())
        log=diagnostics.Journal('stream',Path(folder)/'logs',control=True)
        self.t.s.record=log
        await self.request('Review the page')
        log('action.result',seq=50,result='blocked')
        log('tool.returned',seq=50,result='blocked')
        self.t.s.goal.ambiguous=True
        for _ in range(4):
            out=await self.t.f.run_plan(click())
            self.assertEqual(out['status'],'blocked')
        log('log.end')
        events=[json.loads(line) for line in log.path.read_text().splitlines()]
        self.assertEqual(events[-1]['blocked'],5)
        self.assertEqual(sum(r['event']=='tool.returned' and r.get('result')=='blocked' for r in events),5)
        self.assertTrue(all('output' not in r for r in events))


class Research(unittest.IsolatedAsyncioTestCase):
    def test_split_diagnosis_and_explicit_retries(self):
        t=public_lookup.Topic()
        t.hear(1,'Can you research why T3 codes',1)
        self.assertEqual(t.decide()[0],'incomplete')
        t.hear(2,'Claude connector only uses the API key',7)
        questions=[]
        for n,phrase in enumerate(('', 'I think you should check online','Can you look online , Google it')):
            if n:t.hear(n+2,phrase,7+35*n)
            kind,q=t.decide()
            self.assertEqual(kind,'public')
            self.assertIn('T3 Code',q)
            self.assertIn('Claude',q)
            self.assertNotIn('Google it',q)
            self.assertFalse(public_lookup.unsafe(q))
            questions.append(q)
            t.remember(q)
            t.unverified=True
        self.assertEqual(len(set(questions)),3)

    def test_empty_retry_never_sends_a_pronoun_or_stale_topic(self):
        for phrase in ('I think you should check online','Can you look online, Google it','Check online'):
            t=public_lookup.Topic()
            t.hear(1,'What makes T3 Code special?',1)
            t.remember(t.decide()[1])
            t.hear(2,phrase,310)
            self.assertNotEqual(t.decide()[0],'public')

    async def test_public_request_never_forwards_private_suffix(self):
        t=test_public_lookup.Integration()
        t.enterContext=self.enterContext
        t.addCleanup=self.addCleanup
        t.setUp()
        t.s.actions=True
        t.s.goal=goal_context.Goal()
        await t.connect()
        t.hear('Can you research why T3 Code keeps using the Claude API key PRIVATE_TEST_STRING')
        await t.start()
        query=t.request.await_args.args[0]
        self.assertIn('T3 Code',query)
        self.assertIn('Claude',query)
        self.assertNotIn('PRIVATE_TEST_STRING',query)
        t.s.screen.get.assert_not_called()
        self.assertFalse(t.v.posts)


class Live(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=test_claude.Client.asyncSetUp
    start=test_claude.Client.start
    hear=test_claude.Client.hear
    utterance=test_claude.Client.utterance
    live_reply=test_claude.Client.live_reply
    sent=test_claude.Client.sent

    async def test_worker_does_not_narrate_before_the_result(self):
        self.s.output=Mock()
        async def model(*a,**kw):
            self.live_reply("I'll close it now.")
            self.assertNotIn("I'll close",self.c.transcripts['output'])
            self.assertTrue(self.c.waiting_for_result())
            return answer('The window is still open.')
        self.api.side_effect=model
        await self.start()
        self.assertFalse(self.c.waiting_for_result())
        self.live_reply('The window is still open.')
        self.assertIn('still open',self.c.transcripts['output'])

    async def test_progress_audio_dropped_and_reply_kept(self):
        started=asyncio.Event()
        done=asyncio.Event()
        async def model(*a,**kw):
            started.set()
            await done.wait()
            return answer('The window is open.')
        self.s.output=Mock()
        self.api.side_effect=model
        task=self.start()
        await asyncio.wait_for(started.wait(),2)
        source=self.s
        class Track:
            i=0
            async def recv(self):
                self.i+=1
                if self.i==2:
                    done.set()
                    await task
                if self.i==3:source.stop.set()
                return self.i
        await self.c.drain(Track())
        self.s.output.assert_called_once_with(2)

    async def test_requested_coaching_stays_audible(self):
        self.live_reply('Ready.')
        self.utterance('Talk me through this.')
        async def model(*a,**kw):
            self.assertFalse(self.c.waiting_for_result())
            self.live_reply('First look here.')
            return answer('Here is the field.')
        self.api.side_effect=model
        await self.start()
        self.assertIn('First look here.',self.c.transcripts['output'])
