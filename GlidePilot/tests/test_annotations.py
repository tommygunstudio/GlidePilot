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
        def make(mark):
            self.assertIs(threading.current_thread(), threading.main_thread())
            panel = Mock()
            panel.windowNumber.return_value = 500 + len(self.created)
            self.created.append((mark,panel))
            return panel
        self.enterContext(patch('annotation_panel.make_panel', side_effect=make))
        def raster(panel):
            from annotation_image import Layer
            mark = self.created[-1][0]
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
