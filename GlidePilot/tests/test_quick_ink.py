"""Offline view-only Quick Command with a synthetic dual-display Mac."""
import asyncio
import json
import sys
import threading
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch
from PIL import Image

import action_provider
import quick_context
import quick_ink as ink
from quick_voice import CommandSource
from live_api import Call
import test_visual_loop

class Targets(unittest.TestCase):
    def setUp(self):
        self.point = dict(xy=[250,500])
        self.image = Image.new('RGB',(2000,800),'white')
        self.turn = dict(reference=self.point,reply='Mark is the presenter.',
                         _patch=ink.fingerprint(self.image,self.point['xy']))

    def test_abstain_from_ambiguous_or_mixed_instructions(self):
        for phrase in ('Do not circle this', 'circle it instead', 'circle here then click',
                       'circle both windows','click Save','actually circle Save','circle this and that',
                       'turn off screen sharing','what does this do?', 'circle it', 'circle his face'):
            with self.subTest(phrase=phrase):
                self.assertIsNone(ink.parse(phrase,self.point,[]))
        self.assertIsNone(ink.parse('point here',None,[]))

    def test_short_spoken_variants(self):
        for phrase in ('Draw arrow here.', 'Draw an arrow here', 'Arrow here!',
                       'Show an arrow pointing here', 'Point here', 'Draw arrow to this',
                       'Could you draw arrow here, please?', 'Put an arrow where I’m pointing'):
            with self.subTest(phrase=phrase):
                result = ink.parse(phrase,self.point,[])
                self.assertEqual((result.kind,result.xy),('show_arrow',(250,500)))
        for phrase in ('Circle this', 'draw circle around this', 'Put a circle around this'):
            self.assertEqual(ink.parse(phrase,self.point,[]).kind,'show_circle')
        for phrase in ('draw arrow here then click','no, draw arrow here','draw arrow',
                       'do not draw arrow here','draw arrow here and circle that'):
            self.assertIsNone(ink.parse(phrase,self.point,[]))

    def test_reference_must_still_match(self):
        r = ink.parse('Circle the one we just discussed.',None,[self.turn])
        self.assertEqual(ink.resolve(r,self.image,self.turn)['x'],250)
        self.image.paste('black',(445,365,495,407))
        self.assertIsNone(ink.resolve(r,self.image,self.turn))
        self.assertNotIn('_patch',quick_context.hints(None,[self.turn]))

    def test_face_requires_an_unambiguous_reference(self):
        r = ink.parse('Circle Mark’s head',None,[self.turn])
        self.assertIsNone(ink.parse("Circle Jane's head",None,[self.turn]))
        with patch.object(ink,'boxes',return_value=[('',250,500,65,155)]) as find:
            step = ink.resolve(r,self.image,self.turn)
            self.assertEqual(step['text'],'box 81 220')
            self.assertLess(step['y'],500)
            find.return_value.append(('',350,500,60,130))
            self.assertIsNone(ink.resolve(r,self.image,self.turn))
            find.return_value.pop(0)
            self.assertIsNone(ink.resolve(r,self.image,self.turn))

    def test_only_one_exact_label(self):
        r = ink.parse('Draw an arrow to the Save button.',None,[])
        with patch.object(ink,'boxes',return_value=[('save as',250,500,60,50)]) as find:
            self.assertIsNone(ink.resolve(r,self.image,{}))
            find.return_value.append(('save',750,640,100,30))
            self.assertEqual(ink.resolve(r,self.image,{}),dict(kind='show_arrow',text='',x=750,y=640))
            find.return_value.append(('save',250,500,60,50))
            self.assertIsNone(ink.resolve(r,self.image,{}))

    @unittest.skipUnless(sys.platform=='darwin','Apple Vision')
    def test_vision_orientation_on_synthetic_label(self):
        from PIL import ImageFont, ImageDraw
        font = ImageFont.truetype('/System/Library/Fonts/Helvetica.ttc',28)
        ImageDraw.Draw(self.image).text((1500,80),'Search',fill='black',font=font)
        r = ink.parse('Circle the search box',None,[])
        step = ink.resolve(r,self.image,{})
        self.assertAlmostEqual(step['x'],772,delta=8)
        self.assertAlmostEqual(step['y'],121,delta=12)

@unittest.skipUnless(sys.platform=='darwin','macOS Quick Command')
class Delegations(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        v = self.v = test_visual_loop.Visual()
        v.setUp()
        self.addCleanup(v.s.close)
        v.d.workspace.frontmostApplication.return_value.processIdentifier.return_value=100
        self.marks=[]
        def report(kind,value):
            if kind=='annotation':
                if value.valid():
                    self.marks.append(value.mark)
                    value.receipt.set_result('Verified annotation shown.')
                else:
                    value.receipt.set_result('Cancelled.')
        s=self.s=CommandSource(v.d,v.s.did,None,False,report,threading.Event())
        self.addCleanup(s.close)
        self.enterContext(patch('quick_voice.unlocked',return_value=True))
        self.enterContext(patch('claude_worker.client',side_effect=AssertionError('unexpected network')))
        s.point=dict(xy=[250,500])
        s.ink_window=quick_context.window(v.d)
        s.visual=True
        s.screen=v.s.screen
        from PIL import ImageDraw
        ImageDraw.Draw(v.image).rounded_rectangle((394,386,606,414),radius=14,fill='#777777')
        s.online=True
        s.speaker.sync=AsyncMock()
        c=self.c=Call(s,s.stop,report,limit=120)
        c.ready=True
        c.deadline=time.monotonic()+120
        c.channel=Mock(readyState='open')

    def tearDown(self):
        self.assertFalse(self.v.posts)
        self.v.d.execute.assert_not_called()
        self.v.d.activate.assert_not_called()
        self.v.d.ax.AXUIElementPerformAction.assert_not_called()

    def hear(self,text):
        self.c.message(json.dumps(dict(type='session.input_transcript.delta',delta=text)))

    def delegate(self):
        meta=dict(id='real',target='client' if self.c.claude else 'responses')
        self.c.message(json.dumps(dict(type='session.delegation.created',delegation=meta)))

    async def prepare(self,text='Circle this'):
        s,c=self.s,self.c
        self.hear(text)
        s.last_input=time.monotonic()-.6
        s.captured_at=time.monotonic()
        s.capture_done.set()
        await s.tick(c)
        self.assertFalse(s.released)
        self.assertIsNotNone(s.lookup)
        await s.lookup
        self.assertFalse(self.marks)

    async def release(self):
        self.s.sent_at=time.monotonic()-.3
        await self.s.tick(self.c)
        self.assertTrue(self.s.released)

    async def test_client_delegation_during_buffering(self):
        s,c=self.s,self.c
        s.claude_key='sk-ant-'+'dummy'*6
        s.claude_model=action_provider.SONNET
        await c.negotiate(Mock(return_value='ok'),'fake','')
        await self.prepare()
        self.delegate()
        s.packets.append(bytes(1920))
        await s.tick(c)
        self.assertIsNone(c.claude.task)
        self.assertFalse(self.marks)
        s.pcm()
        await self.release()
        await c.claude.task
        self.assertEqual([m.pos for m in self.marks],[(-500,400)])
        self.assertAlmostEqual(self.marks[0].size[0],212,delta=4)
        self.assertTrue(s.ink_receipt.startswith('The requested guide is verified'))
        self.assertIsNone(c.error)

    async def test_pointer_when_active_app_has_no_window(self):
        s=self.s
        self.v.d.workspace.frontmostApplication.return_value.processIdentifier.return_value=1234
        s.ink_window=None
        s.pointed_window=ink.pointed_window(s)
        self.assertIsNotNone(s.pointed_window)
        await self.prepare('Draw arrow here')
        await self.release()
        self.delegate()
        await asyncio.gather(*self.c.work)
        self.assertEqual([m.pos for m in self.marks],[(-500,400)])

    async def test_missing_active_window_never_retargets_after_change(self):
        s=self.s
        s.ink_window=None
        s.pointed_window=ink.pointed_window(s)
        await self.prepare('Draw arrow here')
        await self.release()
        self.v.sim.apps[21]=101
        self.delegate()
        await asyncio.gather(*self.c.work)
        self.assertFalse(self.marks)

    async def test_unknown_control_defers_to_provider(self):
        self.v.image.paste('white',(0,0,*self.v.image.size))
        await self.prepare()
        self.assertIsNone(self.s.lookup.result())
        await self.release()
        self.delegate()
        await asyncio.gather(*self.c.work)
        self.assertFalse(self.marks)
        self.assertIsNone(self.s.ink_receipt)

    async def test_reservation_cannot_execute_a_partial_request(self):
        s,c=self.s,self.c
        s.claude_key='sk-ant-'+'dummy'*6
        s.claude_model=action_provider.SONNET
        await c.negotiate(Mock(return_value='ok'),'fake','')
        self.hear('Draw')
        await s.tick(c)
        self.assertFalse(s.reserved)
        s.capture_done.set()
        await s.tick(c)
        self.assertTrue(s.reserved)
        self.assertIsNone(s.lookup)
        self.delegate()
        self.hear(' arrow here')
        await s.tick(c)
        self.assertFalse(s.released)
        self.assertFalse(self.marks)
        self.assertIsNotNone(s.lookup)
        await s.lookup
        self.assertIsNone(c.claude.task)

    async def test_no_delegation_no_mark(self):
        await self.prepare()
        await self.release()
        self.assertFalse(self.marks)

    async def test_responses_and_duplicate_tool(self):
        self.s.point=dict(xy=[750,500])
        await self.prepare('Please point to this.')
        await self.release()
        self.delegate()
        await asyncio.gather(*self.c.work)
        self.assertEqual([m.pos for m in self.marks],[(500,400)])
        item=dict(type='function_call',call_id='duplicate',name='mac_guidance',
                  arguments=json.dumps(dict(kind='show_arrow',x=10,y=10,text='')))
        self.s.backend(self.c,dict(type='response.output_item.done',item=item))
        await asyncio.gather(*self.c.work)
        self.assertEqual(len(self.marks),1)

    async def test_changed_words_discard_lookup(self):
        await self.prepare()
        self.hear(', actually do not draw')
        self.s.last_input=time.monotonic()-1
        await self.release()
        self.delegate()
        await asyncio.gather(*self.c.work)
        self.assertFalse(self.marks)

    async def test_window_change_or_lock_invalidates(self):
        await self.prepare()
        await self.release()
        self.v.d.windows.return_value=[]
        self.v.d.windows.side_effect=None
        self.delegate()
        await asyncio.gather(*self.c.work)
        self.assertFalse(self.marks)

    async def test_new_pixels_do_not_receive_stale_ink(self):
        await self.prepare()
        await self.release()
        self.v.image.paste('black',(400,330,585,470))
        self.delegate()
        await asyncio.gather(*self.c.work)
        self.assertFalse(self.marks)

    async def test_control_never_gets_lookup(self):
        self.s.actions=True
        self.hear('Circle this')
        self.s.capture_done.set()
        self.s.prepare_mark(self.c,time.monotonic()+1)
        self.assertIsNone(self.s.lookup)
