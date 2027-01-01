"""Simulate a remote app with a visible caret but no native text field."""
import unittest
from unittest.mock import patch

import test_build115
from test_action_sequence import click, key, step


class RemoteRetry(unittest.IsolatedAsyncioTestCase):
    setUp=test_build115.Dispatch.setUp
    request=test_build115.Dispatch.request

    async def asyncSetUp(self):
        await self.request('Enter the sample domain')
        self.f=self.t.f
        self.g=self.t.s.goal
        self.write=step('type',text='sample.test')
        self.visual=step('visual_type','Screen',text='sample.test',x=250,y=500)
        self.f.k.field.update(AXRole='AXGroup',AXValue=None)
        self.t.d.q.CGEventCreateKeyboardEvent.side_effect=lambda _,code,down:(code,down)
        self.enterContext(patch('visual_entry.secure_input',return_value=False))

    async def focus(self):
        with patch('action_sequence.clicked_field',return_value=None):
            out=await self.f.run_plan(click(),self.write,key('enter'))
        self.assertEqual(out['status'],'blocked',out)
        self.assertIn('No text sent',out['result'])
        self.assertEqual(len(self.f.v.posts),3)
        self.assertFalse(self.f.k.steps())
        self.assertFalse(self.g.repeated(self.visual,self.t.s.view))
        self.assertFalse(self.g.repeated(key('return'),self.t.s.view))

    async def test_same_request_visual_entry_and_finish(self):
        await self.focus()
        await self.f.run_plan(step('observe'))
        out=await self.f.run_plan(self.visual)
        self.assertEqual(out['status'],'delivered',out)
        self.assertEqual(len(self.f.v.posts),3+2*len('sample.test'))
        self.assertFalse(self.f.k.steps())
        self.assertFalse(self.g.uncertain_now)

    async def test_retry_after_user_follow_up(self):
        await self.focus()
        await self.request('Yes, try again.')
        out=await self.f.run_plan(self.visual)
        self.assertEqual(out['status'],'delivered',out)
        self.assertEqual(len(self.f.v.posts),3+2*len('sample.test'))

    async def test_no_fallback_to_secure_input(self):
        await self.focus()
        with patch('visual_entry.secure_input',return_value=True):
            out=await self.f.run_plan(self.visual)
        self.assertEqual(out['status'],'blocked',out)
        self.assertEqual(len(self.f.v.posts),3)

    async def test_actual_uncertain_write_not_replayed_or_submitted(self):
        self.f.k.field.update(AXRole='AXTextField',AXValue='')
        native=self.t.s.controls.run_step
        def fault(step,*args,**kw):
            if step['kind']=='type':
                native(step,*args,**kw)
                raise RuntimeError('lost response')
            return native(step,*args,**kw)
        with patch.object(self.t.s.controls,'run_step',side_effect=fault):
            out=await self.f.run_plan(click(),self.write,key('enter'))
        self.assertEqual(out['status'],'blocked')
        self.assertEqual(self.f.k.steps(),['type'])
        self.assertTrue(self.g.repeated(self.visual,self.t.s.view))
        self.assertFalse(self.g.repeated(key('return'),self.t.s.view))
        await self.request('Try again')
        self.assertEqual((await self.f.run_plan(self.visual))['status'],'blocked')
        self.assertEqual(self.f.k.steps(),['type'])

    async def test_keyboard_shortcut_does_not_lock_unsent_write(self):
        with patch('keyboard_sequence.ready_field',return_value=None):
            out=await self.f.run_plan(key('cmd+a'),self.write,key('enter'))
        self.assertEqual(out['status'],'blocked')
        self.assertEqual(self.f.k.steps(),['cmd+a'])
        self.assertTrue(self.g.repeated(key('cmd+a'),self.t.s.view))
        self.assertFalse(self.g.repeated(self.visual,self.t.s.view))
        self.assertFalse(self.g.repeated(key('enter'),self.t.s.view))

    async def test_speech_after_click_does_not_reserve_future_text(self):
        import asyncio
        native=self.t.s.controls.run_step
        def interrupt(action,*args,**kw):
            result=native(action,*args,**kw)
            if action['kind']=='click':
                self.t.speech('wait')
            return result
        with patch.object(self.t.s.controls,'run_step',side_effect=interrupt):
            self.f.send(click(),self.write,key('enter'))
            await asyncio.gather(*list(self.t.c.work))
        self.assertEqual(len(self.f.v.posts),3)
        self.assertTrue(self.g.repeated(click(),self.t.s.view))
        self.assertFalse(self.g.repeated(self.visual,self.t.s.view))
        self.assertFalse(self.g.repeated(key('enter'),self.t.s.view))
        await self.request('Enter it now')
        self.assertEqual((await self.f.run_plan(self.visual))['status'],'delivered')

    async def test_lost_visual_key_up_not_replayed(self):
        q=self.t.d.q
        def post(_,event):
            self.f.v.posts.append(event)
            if len(self.f.v.posts)==2:
                raise RuntimeError('unknown post')
        q.CGEventPost.side_effect=post
        self.assertEqual((await self.f.run_plan(self.visual))['status'],'blocked')
        self.assertTrue(self.g.repeated(self.write,self.t.s.view))
        await self.request('Try again')
        self.assertEqual((await self.f.run_plan(self.visual))['status'],'blocked')
        self.assertEqual(len(self.f.v.posts),2)
