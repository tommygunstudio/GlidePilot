"""Synthetic Mac windows, real tool dispatch, no desktop input or screen access."""
import asyncio
import base64
import json
from io import BytesIO
from pathlib import Path
from dataclasses import replace
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import action_sequence
import annotations as guides
from display_map import DesktopMap
import mcp_tools
import test_action_sequence as sequence
import visual_loop as visual


class Coordinates(unittest.TestCase):
    def setUp(self):
        self.layout = (
            (1, True, (0, 0, 1600, 1000)),
            (2, False, (-1600, -200, 1600, 1200)),
            (3, False, (0, -1000, 1600, 1000)),
            (4, False, (0, 1000, 1600, 1000)))
        self.scope = DesktopMap(self.layout)

    def test_mixed_scale_and_offset_displays(self):
        # Simulate 2x backing pixels on the built-in and upper displays. The
        # composite is further downsampled before the model receives it.
        images = {i: Image.new('RGB', (w*scale, h*scale), (i*40, 0, 0))
                  for i, _, (_, _, w, h) in self.layout
                  for scale in [2 if i in (1,3) else 1]}
        composite = self.scope.compose(images)
        self.assertLess(composite.width, 3200)
        view = visual.View(1, composite, (), None)
        for did, x, y, expected, frame in (
                (1, 750, 500, (800, 500), (0, 0, 1600, 1000)),
                (2, 250, 500, (-800, 500), (-1600, 0, 1600, 1200)),
                (3, 750, 200, (800, 1400), (0, 1000, 1600, 1000)),
                (4, 750, 900, (800, -700), (0, -1000, 1600, 1000)),
                (4, 1000, 1000, (1599, -999), (0, -1000, 1600, 1000))):
            step = sequence.step('show_circle', 'Screen', x=x, y=y)
            display, pos, _ = guides.location(self.scope, self.layout, view, step)
            self.assertEqual(display[0], did)
            pixel = tuple(min(n-1, int(n*v/1000)) for n,v in zip(composite.size,(x,y)))
            self.assertEqual(composite.getpixel(pixel)[0], did*40)
            (l,b,w,h), (px,py) = guides.placement(display, pos, frame)
            self.assertEqual((l+px,b+py), expected)
            self.assertTrue(0 <= px <= w and 0 <= py <= h)
            self.assertTrue(frame[0] <= l <= frame[0]+frame[2]-w)
            self.assertTrue(frame[1] <= b <= frame[1]+frame[3]-h)

    def test_clip_and_alpha_on_detail_without_changing_raw_capture(self):
        from annotation_image import Layer
        base = Image.new('RGB',self.scope.size,'black')
        raw = Image.new('RGB',(320,300),'black')
        layer = Layer(2,(-810,480,30,40),Image.new('RGBA',(60,80),(0,240,160,128)))
        view = visual.View(1,base,(),None,(250,500,100,100),raw,scope=self.scope,layers=(layer,))
        self.assertEqual(view.render().getpixel((0,0)),(0,120,80))
        self.assertEqual(view.render().getpixel((21,21)),(0,0,0))
        self.assertIsNone(raw.getbbox())
        self.assertIsNone(base.getbbox())
        self.assertFalse(visual.same_view(view,replace(view,layers=())))
        self.assertFalse(visual.same_region(view,replace(view,layers=())))
        self.assertTrue(view.overview().getbbox())

    def test_detail_gap_and_display_change(self):
        view = visual.View(1, Image.new('RGB',(800,600)), (), None)
        step = sequence.step('show_arrow','Detail',x=500,y=500)
        self.assertIsNone(guides.location(self.scope,self.layout,view,step))
        view = replace(view, crop=(150,400,200,200), detail=Image.new('RGB',(1280,1200)))
        self.assertEqual(guides.location(self.scope,self.layout,view,step)[1], (-800,500))
        gap = sequence.step('show_circle','Screen',x=100,y=50)
        self.assertIsNone(guides.location(self.scope,self.layout,view,gap))
        self.assertIsNone(guides.location(self.scope,self.layout[:-1],view,step))
        with self.assertRaises(ValueError):
            guides.placement(self.layout[0],(800,500),(0,0,1440,900))


@unittest.skipUnless(sys.platform == 'darwin', 'Mac guidance')
class Guidance(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.f = sequence.Sequence()
        self.f.setUp()
        self.s, self.d = self.f.s, self.f.d
        self.d.permissions.return_value = True,True
        self.overlay = guides.Overlay()
        self.addCleanup(self.overlay.clear)
        self.created = []
        def make(mark, *, replacing=None):
            self.assertIs(threading.current_thread(), threading.main_thread())
            panel = Mock()
            panel.windowNumber.return_value = 500 + len(self.created)
            self.created.append((mark,panel))
            return panel
        self.enterContext(patch('annotation_panel.make_panel', side_effect=make))
        def raster(panel):
            from annotation_image import Layer
            mark = next(m for m,p in self.created if p is panel)
            x,y = mark.pos
            return Layer(mark.display[0],(x-10,y-10,20,20),Image.new('RGBA',(40,40),(0,255,128,255)))
        self.enterContext(patch('annotation_image.raster', side_effect=raster))

    async def asyncSetUp(self):
        loop = asyncio.get_running_loop()
        def report(kind, data):
            if kind == 'annotation':
                loop.call_soon_threadsafe(self.overlay.apply, data)
        self.s.report = report

    def tearDown(self):
        self.assertFalse(self.f.v.posts)
        self.d.execute.assert_not_called()
        self.d.activate.assert_not_called()
        self.d.ax.AXUIElementPerformAction.assert_not_called()
        self.d.ax.AXUIElementSetAttributeValue.assert_not_called()
        self.d.q.CGEventCreateMouseEvent.assert_not_called()
        self.d.q.CGEventPost.assert_not_called()

    def view_only(self):
        from live_desktop import DesktopSource
        from live_api import Call
        s = DesktopSource(self.d,self.s.did,None,False,self.s.report,threading.Event())
        self.addCleanup(s.close)
        self.d.workspace.frontmostApplication.return_value.processIdentifier.return_value=100
        self.d.input_allowed.side_effect=AssertionError('No control check in view only')
        self.d.ax.reset_mock()
        with patch('live_desktop.DesktopCapture',return_value=self.s.screen):
            s.prepare_desktop()
        s.controls.run = Mock(side_effect=AssertionError('Reached desktop dispatcher'))
        c = Call(s,s.stop,Mock())
        c.channel=Mock(readyState='open')
        c.deadline=time.monotonic()+60
        c.ready=True
        s.input_activity(time.monotonic())
        c.message(json.dumps(dict(type='session.delegation.created',delegation=dict(id='guide'))))
        self.assertTrue(s.visual and s.guidance and not s.actions)
        self.addCleanup(s.controls.run.assert_not_called)
        self.addCleanup(self.d.input_allowed.assert_not_called)
        self.addCleanup(self.assertEqual,self.d.ax.mock_calls,[])
        self.guide,self.call=s,c
        return s

    async def guide_call(self,kind,app=None,x=0,y=0,text='',*,tool='mac_guidance',**extra):
        c=self.call
        before=c.channel.send.call_count
        args=dict(kind=kind,x=x,y=y,text=text,**extra)
        if app is not None:args['app']=app
        item=dict(type='function_call',name=tool,call_id='g'+str(len(self.guide.calls)),arguments=json.dumps(args))
        c.message(json.dumps(dict(type='response.event',delegation_id='guide',
                                  event=dict(type='response.output_item.done',item=item))))
        await asyncio.gather(*list(c.work))
        self.assertIsNone(c.error)
        if before==c.channel.send.call_count:return None
        output=json.loads(c.channel.send.call_args_list[-2].args[0])['item']['output']
        if isinstance(output,str):return json.loads(output)
        self.assertEqual(output[1]['type'],'input_image')
        return json.loads(output[0]['text'])

    def test_training_delegation_and_speech_are_independent_of_control(self):
        import action_models
        s=self.view_only()
        s.action_model=action_models.ASTRA
        s.speaker.enable(True)
        config=s.session()
        self.assertIsNotNone(s.speaker.request)
        self.assertIn('View only',config['instructions'])
        self.assertNotIn('triggers',config)
        self.assertFalse(s.auto_route)
        worker=config['delegation']['responses']
        self.assertEqual(worker['model'],action_models.TERRA)
        self.assertIn(s.did.describe(),worker['instructions'])
        self.assertFalse(worker['parallel_tool_calls'])
        tool,=worker['tools']
        self.assertEqual(tool['name'],'mac_guidance')
        self.assertEqual(set(tool['parameters']['properties']),{'kind','x','y','text'})
        self.assertNotIn('Frontmost',str(config))
        self.assertNotIn('Use app',str(config))
        self.assertEqual(set(tool['parameters']['properties']['kind']['enum']),
                         {'observe','magnify',*guides.KINDS})
        self.assertNotIn('mac_control',str(config))
        self.assertNotIn('goal_check',str(config))
        s.speaker.enable(False)
        self.assertEqual(config,s.session())
        self.assertIsNone(s.speaker.request)

    def simulate_tour(self):
        self.enterContext(patch('walkthrough_panel.prepare',
                                side_effect=lambda marks, old: ((m,None) for m in marks)))
        self.enterContext(patch('annotation_panel.panel_for_view',
                                side_effect=lambda mark,_: __import__('annotation_panel').make_panel(mark)))
        self.enterContext(patch('walkthrough_panel.reduce_motion',return_value=False))

    async def test_one_call_two_displays_and_group_replacement(self):
        self.simulate_tour()
        s = self.view_only()
        self.assertIn('numbered walkthrough',s.session()['instructions'])
        await self.guide_call('observe')
        await self.guide_call('show_label',x=250,y=500,text='Keep')
        before = s.screen.get.call_count
        result = await self.guide_call('show_walkthrough',x=250,y=500,
                                       text='Start | 750,500 Finish')
        self.assertEqual(result['status'],'verified',result)
        self.assertIn('2-step walkthrough',result['result'])
        self.assertEqual(s.screen.get.call_count-before,2)  # One freshness check and one returned view.
        self.assertEqual([m.pos for m,_ in self.created[1:]],[(-500,400),(500,400)])
        self.assertEqual(len(s.view.layers),3)
        self.assertEqual(s.picture().getpixel((1500,400)),(0,255,128))
        result = await self.guide_call('replace_walkthrough',x=750,y=500,text='New | 250,500 Last')
        self.assertEqual(result['status'],'verified')
        self.assertEqual(list(self.overlay.panels),[500,503,504])
        await self.guide_call('replace_arrow',x=750,y=500)
        self.assertEqual(list(self.overlay.panels),[500,505])
        await self.guide_call('clear_annotations')
        self.assertFalse(self.overlay.groups)

    async def test_tour_detail_and_control(self):
        self.simulate_tour()
        await self.f.v.step('observe')
        await self.f.v.step('magnify','Frontmost',750,500)
        status = await self.f.v.step('show_walkthrough','Detail',500,500,'First | 600,500 Second')
        self.assertEqual(status,'verified')
        self.assertEqual(self.created[0][0].pos,(500,400))
        self.assertGreater(self.created[1][0].pos[0],500)

    async def test_tour_late_target_change_no_partial_marks(self):
        self.view_only()
        await self.guide_call('observe')
        with patch('live_desktop.same_patch',side_effect=[True,False]):
            result = await self.guide_call('show_walkthrough',x=250,y=500,text='One | 750,500 Two')
        self.assertEqual(result['status'],'blocked')
        self.assertFalse(self.overlay.panels)
        self.assertFalse(self.created)

    def test_tour_limits_and_standalone(self):
        import view_guidance
        for text in ('One','One | 0,0 Two','One | 1001,50 Too far','One | 1,1 ',
                     'One | 1,1 '+'x'*37,'One | 2,3 Two | 2,3 Repeat',
                     'One' + ''.join(f'| {n},50 Label' for n in range(1,7))):
            with self.subTest(text=text), self.assertRaises(ValueError):
                view_guidance.parse(dict(kind='show_walkthrough',x=0,y=0,text=text))
        with self.assertRaises(ValueError):
            action_sequence.parse(dict(actions=[sequence.step('show_walkthrough','Screen','One | 1,1 Two'),
                                                sequence.click()]))

    def test_interrupted_reveal_rolls_back_to_prior_stack(self):
        import annotation_image
        self.simulate_tour()
        queue = []
        self.overlay.after = lambda ms,fn:queue.append(fn)
        mark = guides.Mark(self.d.displays()[0],(60,60),'show_arrow','')
        owner = object()
        self.overlay.apply(guides.Request(mark,lambda:True,time.monotonic(),owner=owner))
        before = annotation_image.layers
        active = True
        first = replace(mark,kind='show_walkthrough',label='Start')
        def tour():
            req = guides.Request(first,lambda:active,time.monotonic(),owner=owner,replace_view=before,
                                 more=(replace(first,pos=(140,150),label='Next'),))
            self.overlay.apply(req)
            return req
        with patch.object(guides,'MAX_MARKS',1):
            self.assertIn('limit',tour().receipt.result())
        pending = tour()
        self.assertEqual(self.overlay.progress,'Step 1 of 2')
        self.assertEqual(len(annotation_image.layers),2)
        active = False
        queue.pop()()
        self.assertEqual(pending.receipt.result(),'Cancelled.')
        self.assertEqual(annotation_image.layers,before)
        self.assertEqual(list(self.overlay.panels),[500])
        active = True
        pending = tour()
        self.overlay.clear()
        queue.pop()()
        self.assertEqual(pending.receipt.result(),'Cancelled.')
        self.assertFalse(annotation_image.layers)
        self.assertFalse(visual.annotation_panels)

    def test_reduce_motion_and_expired_handoff(self):
        self.simulate_tour()
        self.overlay.after = Mock()
        mark = guides.Mark(self.d.displays()[0],(60,60),'show_walkthrough','One')
        with patch('walkthrough_panel.reduce_motion',return_value=True):
            req = guides.Request(mark,lambda:True,time.monotonic(),more=(replace(mark,pos=(200,60)),))
            self.overlay.apply(req)
            self.assertIn('Verified',req.receipt.result())
            self.assertEqual(len(self.overlay.panels),2)
        late = replace(req,receipt=guides.Future(),deadline=time.monotonic()-1)
        self.overlay.apply(late)
        self.assertEqual(late.receipt.result(),'Cancelled.')
        self.assertEqual(len(self.overlay.panels),2)
        self.overlay.after.assert_not_called()

    def test_numbered_label_alignment_and_edges(self):
        from walkthrough import layout
        screen = (-1600,-200,1600,1000)
        visible = (-1600,-150,1600,906)
        for anchor in ((-1599,798),(-10,200),(-920,-185),(-850,460)):
            frame,badge,tail = layout(anchor,210,screen,visible,[])
            x,y,w,h = frame
            self.assertTrue(-1600<=x<=anchor[0]<=x+w<=0)
            self.assertTrue(-200<=y<=anchor[1]<=y+h<=800)
            a,b,u,v = badge
            self.assertTrue(-1600<=a<=-u and -150<=b<=756-v)
            self.assertFalse(a<=anchor[0]<=a+u and b<=anchor[1]<=b+v)
            _,second,_ = layout(anchor,210,screen,visible,[badge])
            l,t,sw,sh = second
            self.assertTrue(l+sw<=a or l>=a+u or t+sh<=b or t>=b+v)

    def test_short_labels_fit_and_narrow_screens_do_not(self):
        from walkthrough import layout
        screen = (0,0,1440,900)
        for width in (60,77,99,100):
            _,badge,_ = layout((700,400),width,screen,screen,[])
            self.assertEqual(badge[2],width)
        for small in ((0,0,115,900),(0,0,1440,49)):
            with self.assertRaises(ValueError):
                layout((50,20),77,small,small,[])

    def test_tour_failed_last_frame_preserves_previous(self):
        import annotation_image
        self.simulate_tour()
        mark = guides.Mark(self.d.displays()[0],(60,60),'show_walkthrough','One')
        req = guides.Request(mark,lambda:True,time.monotonic(),more=(replace(mark,pos=(200,60)),))
        with patch('annotation_image.raster',side_effect=[Mock(),ValueError]):
            self.overlay.apply(req)
        self.assertIn('Stopped',req.receipt.result())
        self.assertFalse(annotation_image.layers)
        self.assertFalse(self.overlay.panels)
        self.assertEqual(len(self.created),2)
        for _,panel in self.created:
            panel.close.assert_called_once()

    async def test_cards_and_previews_without_control(self):
        s = self.view_only()
        s.speaker.enable(True)
        self.assertIn('floating summaries',s.session()['instructions'])
        self.assertIn('explain the key point aloud',s.session()['instructions'])
        self.assertIsNotNone(s.speaker.request)
        await self.guide_call('observe')
        for kind, text in (('show_card','Travel | Meet at the station.'),
                           ('show_preview','bars | Time | A=0 | B=3.5'),
                           ('replace_preview','palette | Sea | #126D6A | #A5FAEE'),
                           ('show_preview','crop | Selection | 100 200')):
            reply = await self.guide_call(kind,x=250,y=500,text=text)
            self.assertEqual(reply['status'],'verified',reply)
            self.assertIn('GlidePilot cards',reply['image'])
        self.assertEqual(len(self.overlay.panels),3)
        self.assertEqual([mark.card.style for mark,_ in self.created],['note','bars','palette','crop'])
        self.assertEqual(self.created[-1][0].card.data[0].getpixel((100,80)),(255,255,255))
        self.assertEqual(s.picture().getpixel((500,400)), (0,255,128))
        await self.guide_call('magnify',x=750,y=500)
        result = await self.guide_call('replace_card',x=500,y=500,text='Update | Keep the first two.')
        self.assertEqual(result['status'],'verified',result)
        self.assertEqual(self.created[-1][0].pos,(500,400))
        self.assertEqual(len(self.overlay.panels),3)
        await self.guide_call('clear_annotations')
        self.assertFalse(self.overlay.panels)
        self.assertEqual(s.picture().getpixel((500,400)), (255,255,255))

    async def test_cards_in_control_stay_passive(self):
        await self.f.v.step('observe')
        text = 'Recipe | Use a low heat.'
        self.assertEqual(await self.f.v.step('show_card','Screen',250,500,text),'verified')
        self.assertEqual(await self.f.v.step('replace_preview','Screen',250,500,'crop|Pan|80 90'),'verified')
        self.assertEqual(len(self.overlay.panels),1)
        with self.assertRaises(ValueError):
            action_sequence.parse(dict(actions=[sequence.step('show_card','Screen',text),sequence.click()]))

    async def test_live_trainer_without_accessibility(self):
        s=self.view_only()
        self.assertEqual((await self.guide_call('observe'))['status'],'observed')
        for kind,label in [('show_circle',''),('show_label','Search'),('show_drawing','M0,0 L100,100')]:
            result=await self.guide_call(kind,'Screen',250,500,label)
            self.assertEqual(result['status'],'verified',result)
            self.assertIn('Mint ink',result['image'])
        self.assertEqual(s.picture().getpixel((500,400)),(0,255,128))
        s.input_activity(time.monotonic(),new_turn=True)
        s.delegated()
        await self.guide_call('magnify',x=750,y=500)
        result=await self.guide_call('show_arrow','Detail',500,500)
        self.assertEqual(result['status'],'verified',result)
        self.assertEqual([m.pos for m,_ in self.created],[(-500,400)]*3+[(500,400)])
        self.assertEqual(len(self.overlay.panels),4)
        self.assertEqual((await self.guide_call('clear_annotations'))['status'],'verified')
        self.assertFalse(self.overlay.panels)

    async def test_first_request_on_floating_menu_and_desktop(self):
        self.view_only()
        box = (-900, 30, 900, 650)
        for layer in (3, 24, 101, -1, None):
            with self.subTest(layer=layer):
                rows = () if layer is None else ((123, 21, layer, box),)
                with patch.object(visual, 'stack', return_value=rows):
                    await self.guide_call('observe')
                    reply = await self.guide_call('show_arrow', x=250, y=500)
                    self.assertEqual(reply['status'], 'verified', reply)
                    self.assertEqual(self.created[-1][0].pos, (-500, 400))
        self.assertEqual(len(self.created), 5)

    async def test_desktop_marks_ignore_earlier_ink_and_invisible_windows(self):
        self.view_only()
        rows = [dict(kCGWindowOwnerPID=123, kCGWindowNumber=22, kCGWindowAlpha=0,
                     kCGWindowLayer=101, kCGWindowBounds=dict(X=-900,Y=30,Width=900,Height=650))]
        with patch.object(self.d,'windows',return_value=rows):
            await self.guide_call('observe')
            self.assertEqual((await self.guide_call('show_arrow',x=250,y=500))['status'],'verified')
            rows.insert(0,dict(rows[0],kCGWindowOwnerPID=self.d.own_pid,
                               kCGWindowNumber=500,kCGWindowAlpha=1))
            self.assertEqual(visual.stack(self.d), ())
            self.assertIsNone(visual.hit((),(-500,400),self.guide.did.layout[0],self.d))
            self.assertEqual((await self.guide_call('show_circle',x=250,y=500))['status'],'verified')
        self.assertEqual(len(self.created), 2)

    async def test_popup_dismissed_or_replaced_requires_new_view(self):
        self.view_only()
        box = (-900, 30, 900, 650)
        popup = (123, 21, 101, box)
        for after in ((), ((123, 22, 101, box),), ((self.d.own_pid, 24, 3, box),)):
            with patch.object(visual, 'stack', return_value=(popup,)) as stack:
                await self.guide_call('observe')
                stack.return_value = after
                reply = await self.guide_call('show_arrow', x=250, y=500)
                self.assertEqual(reply['status'], 'blocked')
        self.assertFalse(self.created)

    async def test_desktop_ink_does_not_require_keyboard_focus(self):
        self.view_only()
        with patch.object(visual, 'stack', return_value=()):
            await self.guide_call('observe')
            self.d.workspace.frontmostApplication.return_value.processIdentifier.return_value=999
            reply = await self.guide_call('show_circle', x=250, y=500)
            self.assertEqual(reply['status'], 'verified')
        self.assertEqual(len(self.created), 1)

    async def test_training_binds_each_mark_to_last_image(self):
        self.view_only()
        result=await self.guide_call('observe')
        self.assertNotIn('Use app',result['image'])
        await self.guide_call('magnify',x=750,y=500)
        await self.guide_call('magnify',x=500,y=500)
        result=await self.guide_call('show_arrow',x=500,y=500)
        self.assertEqual(result['status'],'verified',result)
        self.assertIn('Close-up',result['image'])
        await self.guide_call('observe')
        await self.guide_call('show_circle',x=250,y=500)
        self.assertEqual([m.pos for m,_ in self.created],[(500,400),(-500,400)])
        self.assertEqual((await self.guide_call('clear_annotations'))['status'],'verified')
        self.assertFalse(self.overlay.panels)

    async def test_training_replays_build_78_and_rejects_mismatched_views(self):
        self.view_only()
        result=await self.guide_call('observe','Screen',0,0,'')
        self.assertEqual(result['status'],'observed',result)
        self.assertEqual((await self.guide_call('show_arrow',x=750,y=500))['status'],'verified')
        await self.guide_call('magnify','Screen',250,500)
        for kind,app in [('show_arrow','Screen'),('clear_annotations','Screen'),('observe','Other')]:
            self.assertEqual((await self.guide_call(kind,app))['status'],'blocked')
        self.assertEqual(len(self.overlay.panels),1)

    async def test_ungrounded_mark_gets_an_image_without_drawing(self):
        s=self.view_only()
        result=await self.guide_call('show_arrow',x=250,y=500)
        self.assertEqual(result['status'],'observed',result)
        self.assertIsNotNone(s.view)
        self.assertFalse(self.created)
        self.assertEqual((await self.guide_call('show_arrow',x=250,y=500))['status'],'verified')
        s.input_activity(time.monotonic(),new_turn=True)
        s.delegated()
        self.assertEqual((await self.guide_call('observe'))['status'],'observed')
        self.assertEqual(len(self.overlay.panels),1)

    async def test_training_rejects_other_tools_and_malformed_calls(self):
        s=self.view_only()
        for name in ('mac_control','mac_files','mac_drag','mac_keyboard'):
            self.assertIsNone(await self.guide_call('end_sharing',tool=name))
        for kind in ('click','point','key','type','open_app','inspect_controls','scroll','record_display',
                     'navigate','project_note','file_open','end_sharing','focus_window','sequence'):
            self.assertEqual((await self.guide_call(kind))['status'],'blocked')
        for extra in (dict(actions=[sequence.click()]),dict(x=True),dict(text='invalid'),dict(delta=0)):
            self.assertEqual((await self.guide_call('clear_annotations',**extra))['status'],'blocked')
        self.assertFalse(s.stop.is_set())
        self.assertFalse(self.created)
        self.s.screen.get.assert_not_called()

    async def test_training_rejects_stale_target_and_cancelled_requests(self):
        s=self.view_only()
        await self.guide_call('observe')
        self.f.v.image.paste('black',(0,0,*self.f.v.image.size))
        result=await self.guide_call('show_arrow','Screen',250,500)
        self.assertEqual(result['status'],'blocked')
        self.assertIn('changed',result['result'])
        s.stop.set()
        self.assertIsNone(await self.guide_call('show_circle','Screen',250,500))
        self.assertFalse(self.created)

    async def test_live_marks_persist_across_target_changes_and_speech_until_end(self):
        await self.f.v.step('observe')
        await self.f.v.step('show_circle','Screen',250,500,'First')
        self.assertEqual(self.created[0][0].pos, (-500,400))
        self.f.v.sim.rows[21] = (-900,30,900,650)
        self.f.v.image.paste('navy',(0,0,*self.f.v.image.size))
        self.s.input_activity(time.monotonic()+100, new_turn=True)
        self.s.delegated()
        await self.f.v.step('magnify',x=750,y=500)
        self.assertEqual(await self.f.v.step('show_arrow','Detail',500,500,'Next'),'verified')
        self.assertEqual(self.created[1][0].pos, (500,400))
        self.assertEqual(visual.annotation_panels, {500,501})
        for _,panel in self.created:
            panel.orderFrontRegardless.assert_called_once()
            panel.makeKeyAndOrderFront_.assert_not_called()
            panel.orderOut_.assert_not_called()
            panel.close.assert_not_called()
        from stream_panel import StreamPanel
        ui=StreamPanel.__new__(StreamPanel)
        ui.agent=None
        ui.live_overlay=self.overlay
        ui.stop,ui.source=self.s.stop,self.s
        ui.answer_review=ui.log=ui.session_menu=ui.state=Mock()
        ui.mute_index=0
        ui.end()
        self.assertTrue(ui.stop.is_set())
        self.assertFalse(visual.annotation_panels)
        self.assertFalse(__import__('annotation_image').layers)
        ui.clear_live_annotations()
        self.s.close()
        for _,panel in self.created:
            panel.close.assert_called_once()

    async def test_view_only_end_discards_delayed_marks_and_video_ink(self):
        from stream_panel import StreamPanel
        s=self.view_only()
        await self.guide_call('observe')
        await self.guide_call('show_arrow',x=750,y=500)
        pending=guides.Request(self.created[0][0],lambda:True,time.monotonic())
        ui=StreamPanel.__new__(StreamPanel)
        ui.live_overlay=self.overlay
        ui.stop,ui.source=s.stop,s
        ui.agent=None
        ui.answer_review=ui.log=ui.session_menu=ui.state=Mock()
        ui.mute_index=0
        s.stop.set()  # remote disconnect before the local End command
        ui.end()
        self.overlay.apply(pending)
        self.assertEqual(pending.receipt.result(),'Cancelled.')
        self.assertFalse(self.overlay.panels)
        self.assertFalse(visual.annotation_panels)
        self.assertEqual(s.picture().getpixel((1500,400)),(255,255,255))

    async def test_drawing_in_live_video_and_tool_result_with_clean_input(self):
        await self.f.v.step('observe')
        path = ' '.join(Path(__file__).with_name('portrait.path').read_text().split())
        self.assertEqual(await self.f.v.step('show_drawing','Screen',250,500,path),'verified')
        image = self.f.v.pixel
        self.assertLess(image.getpixel((image.width//4,image.height//2))[0],70)
        self.assertEqual(self.s.picture().getpixel((500,400)),(0,255,128))
        self.assertEqual(self.s.latest[1].getpixel((500,400)),(255,255,255))
        self.assertEqual(self.s.view.pixels.getpixel((500,400)),(255,255,255))
        self.assertEqual(self.s.recent_frames[-1][1].getpixel((500,400)),(255,255,255))
        old = self.s.view
        self.overlay.clear()
        self.assertEqual(self.s.picture().getpixel((500,400)),(255,255,255))
        self.assertEqual(old.render().getpixel((500,400)),(0,255,128))

    async def test_mcp_visible_drawing_and_detail(self):
        from mcp_desktop import Desktop
        api = Desktop(self.s)
        api.call('desktop_observe',{})
        reply = await asyncio.to_thread(api.call,'desktop_annotate',
                    dict(view=1,style='drawing',path='M10,20 L800,900',x=250,y=500))
        self.assertFalse(reply['isError'])
        result = api.call('desktop_observe',dict(x=250,y=500))
        with Image.open(BytesIO(base64.b64decode(result['content'][1]['data']))) as img:
            self.assertLess(img.getpixel((img.width//2,img.height//2))[0],70)
        self.assertEqual(self.s.view.render(raw=True).getpixel((300,160)),(255,255,255))

    def test_path_is_numeric_bounded_and_standalone(self):
        for text in ('M1,2','M2,3 L-2,1','L1,2 M3,4','M1,2 L4,1001','M1,1 C0,1',
                     'M1,2 '+('L2,2 '*256),'M2,3 <script>'):
            with self.assertRaises(ValueError):
                action_sequence.parse(dict(actions=[sequence.step('show_drawing','Screen',text)]))
        with self.assertRaises(ValueError):
            action_sequence.parse(dict(actions=[sequence.step('show_drawing','Screen','M0,5 L5,5'),sequence.click()]))
        for extra in (dict(style='drawing'),dict(style='label',label='hi',path='abc')):
            with self.assertRaises(ValueError):
                mcp_tools.check('desktop_annotate',dict(view=1,x=5,y=5,**extra))

    async def test_live_clear_and_invalid_mixed_plans(self):
        show = sequence.step('show_label','Screen','Options',250,500)
        clear = sequence.step('clear_annotations')
        for steps in ([show, sequence.click()], [sequence.click(),clear], [show,clear],
                      [dict(show,text='')], [dict(show,text='a'*49)], [dict(show,x=True)],
                      [dict(show,app='Frontmost')], [dict(clear,x=1)]):
            with self.assertRaises(ValueError):
                action_sequence.parse(dict(actions=steps))
        await self.f.v.step('observe')
        self.assertEqual((await self.f.run_plan(show))['status'],'verified')
        self.assertEqual((await self.f.run_plan(clear))['status'],'verified')
        self.assertFalse(self.overlay.panels)
        self.created[0][1].close.assert_called_once()

    async def test_stale_and_covered_views_fail_before_drawing(self):
        show = sequence.step('show_circle','Screen',x=250,y=500)
        self.assertEqual((await self.f.run_plan(show))['status'],'blocked')
        self.s.view = replace(self.s.view,captured=time.monotonic()-13)
        self.assertEqual((await self.f.run_plan(show))['status'],'blocked')
        self.f.v.image.paste('black',(0,0,*self.f.v.image.size))
        self.assertEqual((await self.f.run_plan(show))['status'],'blocked')
        self.assertFalse(self.created)

    async def test_changed_window_and_own_panel_rejected(self):
        show = sequence.step('show_circle','Screen',x=250,y=500)
        await self.f.v.step('observe')
        self.f.v.sim.rows[21] = (-900,30,900,650)
        self.assertEqual((await self.f.run_plan(show))['status'],'blocked')
        self.f.v.sim.apps[21] = self.d.own_pid
        self.d.foreground.return_value = self.d.own_pid,'GlidePilot'
        await self.f.v.step('observe')
        self.assertEqual((await self.f.run_plan(show))['status'],'blocked')
        self.assertFalse(self.created)

    async def test_mcp_detail_consumed_view_disconnect_and_explicit_clear(self):
        from mcp_desktop import Desktop
        api = Desktop(self.s)
        async def call(name, **args):
            return await asyncio.to_thread(api.call,name,args)
        await call('desktop_observe',x=250,y=500)
        mark = dict(view=1,x=500,y=500,style='arrow',label='Here')
        self.assertFalse((await call('desktop_annotate',**mark))['isError'])
        self.assertEqual(self.created[0][0].pos,(-500,400))
        self.assertTrue((await call('desktop_annotate',**mark))['isError'])
        await call('desktop_observe')
        self.assertFalse((await call('desktop_annotate',view=2,x=750,y=500,style='circle'))['isError'])
        self.assertEqual(len(self.overlay.panels),2)
        with patch.object(self.d, 'displays', return_value=self.d.displays()[:1]):
            self.assertFalse((await call('desktop_clear_annotations'))['isError'])
        self.assertFalse(self.overlay.panels)
        await call('desktop_observe')
        self.assertFalse((await call('desktop_annotate',**dict(mark,view=3,x=250,style='label')))['isError'])
        api.close()
        self.assertEqual(len(self.overlay.panels),1)
        self.created[-1][1].close.assert_not_called()

    def test_invalid_mcp_args(self):
        mark = dict(view=1,x=500,y=500,style='label')
        for patch_args in ({},dict(x=False,label='OK'),dict(y=1001,label='OK'),dict(label='a\nb'),
                           dict(label='x'*49),dict(style='click',label='OK'),dict(style='circle',ttl=8)):
            with self.assertRaises(ValueError):
                mcp_tools.check('desktop_annotate',dict(mark,**patch_args))

    def test_late_requests_cannot_restore_cleared_marks_or_evict_existing_ones(self):
        mark = guides.Mark(self.d.displays()[0], (50,50),'show_arrow','')
        old = guides.Request(mark,lambda:True,time.monotonic()-1)
        self.overlay.clear()
        self.overlay.apply(old)
        self.assertEqual(old.receipt.result(),'Cancelled.')
        cancelled = guides.Request(mark,lambda:True,time.monotonic())
        cancelled.receipt.cancel()
        self.overlay.apply(cancelled)
        self.assertFalse(self.created)
        with patch.object(guides,'MAX_MARKS',1):
            for i in range(2):
                request = guides.Request(mark,lambda:True,time.monotonic())
                self.overlay.apply(request)
            self.assertIn('limit',request.receipt.result())
        self.assertEqual(len(self.created),1)
        self.created[0][1].close.assert_not_called()

    def test_only_our_guide_windows_are_ignored(self):
        self.f.v.sim.rows = {500:(0,0,300,300),501:(0,0,300,300),502:(0,0,300,300)}
        self.f.v.sim.apps = {500:self.d.own_pid,501:12,502:self.d.own_pid}
        with patch.object(visual,'annotation_panels',frozenset((500,501))):
            self.assertEqual([row[1] for row in visual.stack(self.d)],[501,502])
    async def test_instead_replaces_only_previous_live_mark_and_also_adds(self):
        import annotation_image
        s = self.view_only()
        await self.guide_call('observe')
        await self.guide_call('show_label',x=750,y=500,text='Keep')
        await self.guide_call('show_arrow',x=250,y=500)
        before = annotation_image.layers
        s.input_activity(time.monotonic(),new_turn=True)
        s.delegated()
        await self.guide_call('observe')
        reply = await self.guide_call('replace_circle',x=250,y=500,text='box 106 35 Search')
        self.assertEqual(reply['status'],'verified',reply)
        self.assertIn('replaced',reply['result'])
        self.assertEqual(list(self.overlay.panels),[500,502])
        self.assertEqual(visual.annotation_panels,{500,502})
        self.assertEqual(annotation_image.layers[0],before[0])
        self.assertNotIn(before[1],annotation_image.layers)
        self.created[1][1].close.assert_called_once()
        circle=self.created[-1][0]
        self.assertEqual((circle.kind,circle.size,circle.label),('show_circle',(212,28),'Search'))
        await self.guide_call('show_circle',x=750,y=500)
        self.assertEqual(list(self.overlay.panels),[500,502,503])
        self.assertEqual(len(s.view.layers),3)

    async def test_control_replacement_and_invalid_dimensions(self):
        await self.f.v.step('observe')
        await self.f.v.step('show_arrow','Screen',250,500)
        with patch.object(guides,'MAX_MARKS',1):
            self.assertEqual(await self.f.v.step('replace_circle','Screen',250,500,'box 100 40'),'verified')
        self.assertEqual(list(self.overlay.panels),[501])
        self.assertEqual(self.created[-1][0].size,(200,32))
        for text in ('box 0 10','box 10 1001','box 5 -20','box 1','box 1 2 '+'x'*49):
            with self.assertRaises(ValueError):
                action_sequence.parse(dict(actions=[sequence.step('replace_circle','Screen',text,250,500)]))
        with self.assertRaises(ValueError):
            action_sequence.parse(dict(actions=[sequence.step('replace_arrow','Screen'),sequence.click()]))

    async def test_correction_without_prior_mark_and_render_failure(self):
        import annotation_image
        self.view_only()
        await self.guide_call('observe')
        await self.guide_call('replace_circle',x=250,y=500,text='box 60 40')
        old=annotation_image.layers
        self.assertEqual(len(old),1)
        with patch('annotation_image.raster',side_effect=ValueError):
            result=await self.guide_call('replace_arrow',x=750,y=500)
        self.assertEqual(result['status'],'blocked')
        self.assertEqual(list(self.overlay.panels),[500])
        self.assertEqual(annotation_image.layers,old)
        self.created[0][1].close.assert_not_called()
        self.created[1][1].close.assert_called_once()

    def test_correction_is_scoped_to_session_and_exact_observed_stack(self):
        import annotation_image
        mark=guides.Mark(self.d.displays()[0], (50,50),'show_arrow','')
        live,mcp=object(),object()
        def draw(owner,view=None):
            req=guides.Request(mark,lambda:True,time.monotonic(),owner=owner,replace_view=view)
            self.overlay.apply(req)
            return req
        draw(live)
        stale=annotation_image.layers
        draw(mcp)
        self.assertIn('changed',draw(live,stale).receipt.result())
        self.assertTrue(draw(live,annotation_image.layers).replaced)
        self.assertEqual(list(self.overlay.panels),[501,502])
        self.created[1][1].close.assert_not_called()
        self.overlay.clear()
        self.assertFalse(self.overlay.owners)


class TutorBounds(unittest.TestCase):
    def test_search_pill_mixed_scale_clean_pixels_and_offset_display(self):
        from PIL import ImageDraw
        import guide_bounds
        for bg,fill in ((40,96),(251,232)):
            for scale in (1,2):
                display=(1,False,(-1000,-200,1000,800))
                scope=DesktopMap((display,(2,True,(0,0,2800,1700))))
                image=Image.new('RGB',(1000*scale,800*scale),(bg,)*3)
                draw=ImageDraw.Draw(image)
                draw.rounded_rectangle(tuple(n*scale for n in (60,110,272,138)),
                    radius=14*scale,fill=(fill,)*3)
                draw.text((90*scale,115*scale),'Search',fill='gray')
                raw=scope.compose({1:image,2:Image.new('RGB',(1400,850))})
                view=visual.View(1,raw,(),None)
                pos,size=guide_bounds.fit(scope,display,view,dict(app='Screen'),(-838,-75),None)
                for actual,expected in zip((*pos,*size),(-834,-76,212,28)):
                    self.assertAlmostEqual(actual,expected,delta=5)

    def test_magnified_dimensions_and_absent_edges(self):
        import guide_bounds
        display=(1,True,(0,0,2000,1000))
        scope=DesktopMap((display,))
        view=visual.View(1,Image.new('RGB',scope.size),(),None,(100,100,400,200))
        pos=(500,200)
        self.assertEqual(guide_bounds.fit(scope,display,view,dict(app='Detail'),pos,(250,150)),
                         (pos,(200,30)))
        self.assertEqual(guide_bounds.fit(scope,display,view,dict(app='Screen'),pos,None),
                         (pos,(32,32)))


class SearchFields(unittest.TestCase):
    def test_rounded_search_off_center_with_rim_text_and_cursor(self):
        from PIL import ImageDraw
        import guide_bounds
        for scale in (.46,.6,1,2):
            for bg,fill in ((40,96),(250,229)):
                image=Image.new('L',(860,300),bg)
                draw=ImageDraw.Draw(image)
                draw.rounded_rectangle((80,100,504,156),28,fill=fill,outline=137,width=2)
                draw.text((130,118),'Search',fill=140)
                draw.line((299,99,299,159),fill=0,width=5)
                image=image.resize((round(430*scale),round(150*scale)))
                for dx in (12,46,110,195):
                    with self.subTest(scale=scale,bg=bg,dx=dx):
                        result=guide_bounds.field_edges(image,(-800,-250,430,150),
                            (0,0,*image.size),(-760+dx,-190))
                        self.assertIsNotNone(result)
                        for actual,expected in zip((*result[0],*result[1]),(-654,-186,212,28)):
                            self.assertAlmostEqual(actual,expected,delta=5)

    def test_light_search_icon_is_not_the_left_cap(self):
        from PIL import ImageDraw
        import guide_bounds
        image=Image.new('L',(860,300),252)
        draw=ImageDraw.Draw(image)
        draw.rounded_rectangle((100,100,524,156),28,fill=234,outline=208,width=2)
        draw.ellipse((120,119,137,136),outline=140,width=2)
        draw.line((135,133,144,142),fill=140,width=3)
        draw.line((496,110,496,145),fill=0,width=4)
        image=image.resize((210,73),Image.Resampling.BILINEAR)
        center,size=guide_bounds.field_edges(image,(0,0,430,150),(0,0,*image.size),(248,64))
        self.assertAlmostEqual(center[0],156,delta=4)
        self.assertAlmostEqual(size[0],212,delta=5)

    def test_separators_and_open_ends_are_not_a_field(self):
        import guide_bounds
        image=Image.new('L',(430,150),40)
        image.paste(95,(0,50,430,78))
        self.assertIsNone(guide_bounds.field_edges(image,(0,0,430,150),(0,0,430,150),(225,64)))
