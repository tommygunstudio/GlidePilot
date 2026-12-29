import asyncio
import json
import time
import unittest
from unittest.mock import Mock, patch
from PIL import Image,ImageDraw

import navigation
from thread_fixture import Thread
import thread_review as review


class Reading(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.t=t=Thread()
        self.addCleanup(t.s.close)
        self.enterContext(patch.dict(navigation.SPEEDS,normal=0,review=0))
        self.enterContext(patch('visual_loop.time.sleep',return_value=None))
        self.enterContext(patch('quick_ink.boxes',side_effect=lambda *_:[(str(t.index),0,0,1,1)]))
        await t.v.step('observe')

    async def run_thread(self,delta=-4):
        return await self.t.v.step('scroll_run','Screen',x=500,y=500,delta=delta,text='review')

    async def test_long_review_and_failed_capture(self):
        t=self.t
        t.fail_at=13
        t.s.goal.note='Read thread and report decisions'
        self.assertEqual(await self.run_thread(),'verified')
        r=t.s.goal.review
        self.assertEqual((r.count,len(t.posts),t.failures),(32,32,1))
        self.assertEqual(list(r.evidence),[str(i) for i in range(33)])
        self.assertIn('Bottom reached',r.reason)
        self.assertTrue(any('12 verified' in c and 'Next:' in c and t.s.goal.note in c for c in r.checkpoints))
        self.assertEqual(await self.run_thread(),'blocked')
        self.assertEqual(len(t.posts),32)
        t.d.execute.assert_not_called()

    async def test_no_progress_even_with_changing_sidebar(self):
        t=self.t
        def stuck(_,event):
            if event[0]=='wheel':
                t.posts.append(event)
                ImageDraw.Draw(t.screen).rectangle((0,0,80,100),fill='black')
        t.d.q.CGEventPost.side_effect=stuck
        self.assertEqual(await self.run_thread(),'blocked')
        self.assertEqual(len(t.posts),1)
        self.assertIn('No visible progress',t.s.goal.review.reason)

    async def test_stop_at_top_without_input(self):
        await self.run_thread(3)
        self.assertFalse(self.t.posts)
        self.assertIn('Top reached',self.t.s.goal.review.reason)

    async def test_spoken_stop_during_loop(self):
        t=self.t
        started=asyncio.Event()
        loop=asyncio.get_running_loop()
        def post(tap,event):
            t.post(tap,event)
            if len(t.posts)==4:
                loop.call_soon_threadsafe(started.set)
        t.d.q.CGEventPost.side_effect=post
        with patch.dict(navigation.SPEEDS,review=.05):
            t.v.enqueue('scroll_run','Screen',x=500,y=500,delta=-3,text='review')
            await asyncio.wait_for(started.wait(),3)
            t.c.message(json.dumps(dict(type='session.input_transcript.delta',delta='stop')))
            await asyncio.gather(*list(t.c.work))
        self.assertTrue(t.s.cancel.is_set())
        self.assertEqual(len(t.posts),4)
        self.assertFalse(t.s.stop.is_set())

    async def test_visual_translation_not_animation(self):
        image=Image.new('L',(400,400),255)
        draw=ImageDraw.Draw(image)
        for y in range(0,390,39):
            draw.text((10,y),f'Thread update {y}',font_size=25,fill='black')
        first=review.sample(image)
        self.assertTrue(review.moved(first,review.sample(image.crop((0,50,400,450))),True))
        draw.rectangle((10,10,75,75),fill=0)
        self.assertFalse(review.moved(first,review.sample(image),True))

    async def result(self,kind,text='',app='Frontmost',x=0,y=0):
        t=self.t
        t.v.enqueue(kind,app,x=x,y=y,text=text)
        await asyncio.gather(*list(t.c.work))
        output=json.loads(t.c.channel.send.call_args_list[-2].args[0])['item']['output']
        return json.loads(output if isinstance(output,str) else output[0]['text'])

    async def test_match_facts_to_actual_screen_before_speaking(self):
        t=self.t
        t.pages=3
        with patch('quick_ink.boxes',side_effect=lambda *_:[(('Owner Alice','City Paris','Color Violet')[t.index],0,0,1,1)]):
            await self.run_thread()
        t.c.estimate=Mock()
        t.c.steer_finish=True
        t.c.delegation_id='reading'
        self.assertEqual((await self.result('finish_task','Owner Maya | City Paris'))['status'],'blocked')
        self.assertIsNone(t.s.finished_turn)
        t.v.enqueue('finish_task','Frontmost',text='Owner Alice | City Paris | Color Violet')
        await asyncio.gather(*list(t.c.work))
        notice=json.loads(t.c.channel.send.call_args.args[0])
        self.assertEqual(notice['type'],'session.thinking.append')
        self.assertIn('Owner Alice | City Paris | Color Violet',notice['content'])
        self.assertEqual(len(t.posts),2)

    async def test_bound_and_no_writes_after_read(self):
        t=self.t
        with patch.object(review,'MAX_SCROLLS',16):
            await self.run_thread()
        self.assertIn('limit',t.s.goal.review.reason)
        self.assertEqual(len(t.posts),16)
        for k in ('click','type','chat_send'):
            step=dict(kind=k,app='Screen')
            self.assertFalse(review.allowed(step))
        self.assertFalse(review.allowed(dict(kind='scroll',app='Safari')))
        self.assertEqual((await self.result('click',app='Screen',x=500,y=500))['status'],'blocked')
        t.d.execute.assert_not_called()
        self.assertEqual((await self.result('finish_task','Done'))['status'],'blocked')

    async def test_interrupted_worker_resumes_from_verified_page(self):
        t=self.t
        save=review.Review.save
        def pause(r,source,**kw):
            save(r,source,**kw)
            if r.count==12:
                source.cancel.set()
        with patch.object(review.Review,'save',pause):
            t.v.enqueue('scroll_run','Screen',x=500,y=500,delta=-4,text='review')
            await asyncio.gather(*list(t.c.work))
        self.assertEqual(t.s.goal.review.count,12)
        self.assertEqual(len(t.posts),12)
        t.s.goal.heard('reaffirm')
        t.s.input_activity(time.monotonic(),new_turn=True)
        t.s.delegated()
        await t.v.step('observe')
        await self.run_thread()
        self.assertEqual((t.s.goal.review.count,len(t.posts)),(32,32))
        self.assertEqual(list(t.s.goal.review.evidence),[str(i) for i in range(33)])

    async def test_interrupted_unknown_wheel_never_replayed(self):
        t=self.t
        def interrupt(tap,event):
            if event[0]=='wheel':
                t.posts.append(event)
                t.s.cancel.set()
        t.d.q.CGEventPost.side_effect=interrupt
        t.v.enqueue('scroll_run','Screen',x=500,y=500,delta=-4,text='review')
        await asyncio.gather(*list(t.c.work))
        t.s.goal.heard('reaffirm')
        t.s.input_activity(time.monotonic(),new_turn=True)
        t.s.delegated()
        await t.v.step('observe')
        self.assertEqual(await self.run_thread(),'blocked')
        self.assertIn('uncertain',t.s.goal.review.reason)
        self.assertEqual(len(t.posts),1)

    async def test_only_read_tools_get_extra_model_steps(self):
        from unittest.mock import AsyncMock
        import action_models, action_provider, claude_worker, test_claude
        from test_action_sequence import step
        t=self.t
        t.s.action_model=action_models.AUTO
        t.s.claude_model=action_provider.SONNET
        t.s.claude_key=test_claude.KEY
        t.s.use_quick=True
        self.enterContext(patch.object(claude_worker,'SETTLE',0))
        self.enterContext(patch.object(claude_worker,'STEPS',1))
        self.enterContext(patch.object(claude_worker,'client',return_value=AsyncMock()))
        api=self.enterContext(patch.object(claude_worker,'complete',new_callable=AsyncMock))
        await t.c.negotiate(Mock(return_value='ok'),'fake','sdp')
        scroll=dict(step('scroll','Screen',x=500,y=500),delta=-4)
        click=step('click','Screen',x=500,y=500)
        api.side_effect=[test_claude.tool('mac_control',dict(actions=[a]),str(i))
                         for i,a in enumerate((scroll,scroll,click))]
        test_claude.Client.hear(t,'Read this thread')
        await test_claude.Client.start(t)
        self.assertEqual(api.await_count,3)
        self.assertEqual(len(t.posts),2)
        t.d.execute.assert_not_called()
        self.assertIn('Only reading was extended',str(t.c.channel.send.call_args_list))

    async def test_exception_after_native_input_blocks_replay(self):
        t=self.t
        with patch.object(t.s.controls,'run',side_effect=InterruptedError) as send:
            await self.result('click',app='Screen',x=500,y=500)
            await self.result('observe')
            retry=await self.result('click',app='Screen',x=500,y=500)
            self.assertIn('uncertain',retry['result'])
            self.assertEqual(send.call_count,2)
        self.assertEqual((await self.result('finish_task','Done'))['status'],'blocked')

    async def test_dense_thread_returns_batches_without_losing_middle(self):
        t=self.t
        def lines(*_):
            return [(f'row {t.index} '+('x'*120),0,0,1,1)]
        with patch('quick_ink.boxes',side_effect=lines):
            await self.run_thread()
            r=t.s.goal.review
            self.assertTrue(0<r.count<32)
            self.assertEqual((await self.result('finish_task','Done'))['status'],'blocked')
            for _ in range(4):
                if r.reason and not r.unread_chars:break
                await self.run_thread()
        self.assertEqual(len(t.posts),32)
        self.assertEqual(r.returned,33)
        self.assertFalse(r.partial)
        self.assertIn('row 16',r.verified_quotes('row 16 '+('x'*120)))

    async def test_mixed_task_does_not_receive_extension(self):
        t=self.t
        t.s.goal.changed=True
        self.assertEqual(await self.run_thread(),'blocked')
        self.assertFalse(t.posts)
        await t.v.step('scroll_run','Screen',x=500,y=500,delta=-4,text='normal')
        self.assertEqual(len(t.posts),12)

    async def test_resume_rejects_unrelated_page(self):
        t=self.t
        await t.v.step('scroll','Screen',x=500,y=500,delta=-4)
        t.index=22
        t.screen=t.page()
        t.s.goal.heard('reaffirm')
        t.s.input_activity(time.monotonic(),new_turn=True)
        t.s.delegated()
        await t.v.step('observe')
        self.assertEqual(await self.run_thread(),'blocked')
        self.assertIn('checkpoint',t.s.goal.review.reason)
        self.assertEqual(len(t.posts),1)
