"""Session presentation does not grant input, start a call, or clear annotations."""
from collections import deque
import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from tempfile import TemporaryDirectory
from pathlib import Path

if sys.platform == 'darwin':
    import menu_bar as ui


@unittest.skipUnless(sys.platform == 'darwin', 'Mac status controls')
class MenuTests(unittest.TestCase):
    def setUp(self):
        self.bar = b = ui.MenuBar.__new__(ui.MenuBar)
        b.pilot = Mock()
        b.root = Mock()
        b.p = p = Mock(agent=None, stop=None, testing=False, typing_cancel=None,
                       local=False, live_status='Listening', clip_name=None,
                       fees={'text':''}, review=None)
        b.restart_after = 0
        b.full = b.save_failed = False
        p.actions.get.return_value = False
        p.page = p.home

    def live(self):
        self.bar.p.stop = threading.Event()
        self.bar.p.source.mic.muted = False
        return self.bar.p

    def test_position_on_offset_displays_uses_points(self):
        for scale in (1, 2):
            for x,y in ((0,0),(-1920,-400),(80,1080),(100,-1200)):
                for w in (198, 388):
                    visible = (x, y, 1920/scale, 1080/scale)
                    for position in ui.POSITIONS:
                        left,bottom,width,height = ui.placement(visible,w,position)
                        self.assertTrue(x <= left <= x+visible[2]-width)
                        self.assertTrue(y <= bottom <= y+visible[3]-height)
                        if position=='Top center':
                            self.assertEqual(left+width/2, x+visible[2]/2)

    def test_overlay_start_only_from_idle(self):
        b = self.bar
        self.assertEqual(ui.state(b.p), ui.State('View only','Muted','Start'))
        b.dispatch('start',None)
        b.p.start.assert_called_once_with(False,local=False)
        self.live()
        b.dispatch('start',None)
        b.dispatch('start',b.p.stop)
        self.assertEqual(b.p.start.call_count,1)
        b.p.toggle_actions.assert_not_called()

    def test_no_start_while_editing_or_during_mcp(self):
        b = self.bar
        b.p.page = b.p.editor
        b.dispatch('start',None)
        b.p.agent = Mock(clip=None)
        b.dispatch('start',b.p.agent)
        self.assertEqual(ui.state(b.p).primary,'Stop MCP')
        b.p.start.assert_not_called()

    def test_mute_and_end_are_separate(self):
        p = self.live()
        b = self.bar
        self.assertEqual(ui.state(p).mic,'Mute mic')
        b.dispatch('mic',p.stop)
        p.toggle_mic.assert_called_once()
        p.end.assert_not_called()
        p.source.mic.muted = True
        self.assertEqual(ui.state(p),ui.State('Mic muted','View only','End & mute','Unmute mic'))
        b.dispatch('end',p.stop)
        p.end.assert_called_once()
        p.stop.set()
        self.assertEqual(ui.state(p).primary,'')

    def test_compact_progress_keeps_control_mode_and_mute(self):
        p = self.live()
        p.live_overlay = SimpleNamespace(progress='')
        p.activity = ('Checking the shared view…',float('inf'))
        self.assertEqual(ui.state(p).title,'Reading view…')
        p.activity = ('untrusted chat content',float('inf'))
        self.assertEqual(ui.state(p).title,'Listening')
        p.live_overlay.progress = 'Step 2 of 3'
        self.assertEqual(ui.state(p).title,'Step 2 of 3')
        self.assertEqual(ui.state(p).detail,'View only')
        p.source.mic.muted = True
        self.assertEqual(ui.state(p).title,'Mic muted')
        p.stop.set()
        self.assertEqual(ui.state(p).title,'Ending…')

    def test_recording_and_cost_status(self):
        p = self.live()
        p.actions.get.return_value = True
        p.fees['text']='$2 alert · estimated cost'
        self.assertIn('$2 alert',ui.state(p).detail)
        p.clip_name='private filename'
        self.assertEqual(ui.state(p).detail,'Control · REC')
        p.testing = True
        p.rehearsing = False
        self.assertEqual(ui.state(p).mic,'')

    def test_ignore_click_from_an_earlier_session(self):
        p = self.live()
        old = p.stop
        self.live()
        self.bar.dispatch('mic',old)
        self.bar.dispatch('end',old)
        p.toggle_mic.assert_not_called()
        p.end.assert_not_called()

    def test_switch_preserves_session_and_persists_only_view(self):
        p = self.live()
        token = p.stop
        with TemporaryDirectory() as tmp, patch.object(ui,'FULL_APP',Path(tmp)/'full-window.txt'), \
             patch.object(self.bar,'apply_mode'):
            for full in (True,False):
                self.bar.dispatch('full' if full else 'overlay',token)
                self.assertEqual(ui.local_flags.enabled(ui.FULL_APP),full)
                self.assertEqual(self.bar.full,full)
                self.assertIs(p.stop,token)
                self.assertFalse(token.is_set())
                p.toggle_mic.assert_not_called()
                p.toggle_actions.assert_not_called()
                p.end.assert_not_called()
                self.bar.pilot.overlay.clear.assert_not_called()

    def test_unsaved_view_remains_usable(self):
        with patch.object(ui.local_flags,'save',side_effect=OSError), patch.object(self.bar,'apply_mode'):
            self.bar.choose_mode(True)
            self.assertTrue(self.bar.full)
            self.assertTrue(self.bar.save_failed)

    def ready(self):
        b = self.bar
        b.target = SimpleNamespace(pending=deque(),session=None,menu_session=None,tracking=True)
        b.item, b.controls = Mock(), Mock()
        b.menu_key = b.timer = None
        b.visible, b.check_display = (0,0,100,100), 0
        b.p.notice, b.p.problem = '', False
        b.p.mic.values = []
        b.p.clock = b.p.cost = {'text':''}
        b.p.notice_text.side_effect = lambda text='',warn=False:setattr(b.p,'notice',text) or setattr(b.p,'problem',warn)
        b.root.winfo_ismapped.return_value = False
        return b

    def test_display_loss_keeps_controls(self):
        b = self.ready()
        for before in ((0,0,100,100),None):
            b.visible, b.check_display = before, 0
            b.controls.reset_mock()
            with patch.object(ui.A,'NSScreen') as screen:
                screen.screens.return_value = []
                b.tick()
            self.assertIsNotNone(b.item)
            self.assertEqual(b.visible,before)
            self.assertEqual(b.controls.update.called,before is not None)
        self.assertEqual(b.root.after.call_count,2)

    def test_failed_action_is_reported_and_keeps_controls(self):
        b = self.ready()
        b.target.pending.append(('control',None))
        b.p.toggle_actions.side_effect = RuntimeError
        with patch.object(ui.diagnostics,'current') as log, patch.object(b,'show') as show:
            b.tick()
        log.assert_called_once()
        show.assert_called_once()
        self.assertIsNotNone(b.item)
        self.assertTrue(b.p.problem)
        b.root.after.assert_called_once()

    def test_warnings_from_the_menu_open_the_window(self):
        b = self.ready()
        b.p.session_menu.invoke.side_effect = lambda _:b.p.notice_text('Logs include private speech.',True)
        with patch.object(b,'show') as show:
            for _ in range(2):  # The same warning again is still news.
                b.perform('toggle:Detailed local logs',None)
            self.assertEqual(show.call_count,2)
            b.p.session_menu.invoke.side_effect = None
            b.perform('toggle:Other',None)
            self.assertEqual(show.call_count,2)
            self.assertTrue(b.p.problem)  # An earlier warning is not erased.
            b.full = True
            b.p.session_menu.invoke.side_effect = lambda _:b.p.notice_text('Again',True)
            b.perform('toggle:Other',None)
            self.assertEqual(show.call_count,2)

    def test_closing_the_window_returns_the_keyboard(self):
        b = self.ready()
        front = Mock()
        front.isTerminated.return_value = False
        front.processIdentifier.return_value = -1
        with patch.object(ui.A,'NSApplication') as ns, patch.object(ui.A,'NSWorkspace') as space:
            app = ns.sharedApplication.return_value
            space.sharedWorkspace.return_value.frontmostApplication.return_value = front
            b.show()
            front.processIdentifier.return_value = ui.os.getpid()
            b.remember_front()  # Never remember this app.
            self.assertIs(b.previous,front)
            app.isActive.return_value = False
            b.dismiss()
            front.activateWithOptions_.assert_not_called()
            app.isActive.return_value = True
            b.dismiss()
            app.yieldActivationToApplication_.assert_called_once_with(front)
            front.activateWithOptions_.assert_called_once_with(0)
            front.isTerminated.return_value = True
            b.dismiss()
            front.activateWithOptions_.assert_called_once()

    def test_dock_icon_only_on_mode_transition(self):
        with patch.object(ui.A,'NSApplication') as ns:
            app = ns.sharedApplication.return_value
            app.activationPolicy.return_value = ui.A.NSApplicationActivationPolicyAccessory
            self.bar.dock_icon(False)
            app.setActivationPolicy_.assert_not_called()
            self.bar.dock_icon(True)
            app.setActivationPolicy_.assert_called_once_with(ui.A.NSApplicationActivationPolicyRegular)
            app.activationPolicy.return_value = ui.A.NSApplicationActivationPolicyRegular
            self.bar.dock_icon(False)
            app.setActivationPolicy_.assert_called_with(ui.A.NSApplicationActivationPolicyAccessory)

    def test_one_shot_activity_and_speaker_display(self):
        p=self.live()
        p.command=True
        p.live_status='Working'
        p.activity=('Making a card…',50)
        with patch.object(ui.time,'monotonic',return_value=10):
            p.source.speaker.meter=(0,0)
            self.assertEqual(ui.state(p).title,'Making card…')
            p.source.speaker.meter=(9.9,.5)
            self.assertEqual(ui.state(p),ui.State('Speaking','Mic off · View only','Cancel'))
            p.stop=None
            p.quick_done_until=10.9
            self.assertEqual(ui.state(p),ui.State('Done','Mic off','Start'))
            p.quick_done_until=9
            self.assertEqual(ui.state(p).title,'View only')
