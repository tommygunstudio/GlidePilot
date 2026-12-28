"""Mac Quick Command must use the regular Live session for every voice turn."""
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from unittest.mock import Mock, patch

import command_shortcut as keys
import local_flags


class QuickCommand(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch('host.DATA',self.folder))
        self.enterContext(patch.object(keys,'FILE',self.folder/'command-shortcut.txt'))
        self.unlocked = self.enterContext(patch('proactive_actions.unlocked',return_value=True))
        self.confirm = self.enterContext(patch.object(keys,'confirm_live',return_value=True))
        self.enterContext(patch.object(keys,'login',return_value='Off'))
        self.hotkey = self.enterContext(patch.object(keys,'Shortcut')).return_value
        self.hotkey.name = keys.DEFAULT
        self.hotkey.events = deque()
        self.bar = Mock(restart_after=0)
        self.bar.target.tracking = False
        p = self.p = self.bar.p
        p.stop = p.agent = p.typing_cancel = None
        p.testing = p.local = p.goals_only = p.provider.testing = False
        p.proactive.running = p.proactive.listener = None
        p.win.grab_current.return_value = None
        p.actions.get.return_value = False
        p.provider.claude = True
        p.page = p.home
        self.bar.start.side_effect = lambda **kw: setattr(p,'stop',threading.Event())
        self.q = keys.LiveShortcut(self.bar)

    def send(self,*edges,age=0):
        self.hotkey.events.extend((pressed,time.monotonic()-age) for pressed in edges)
        self.q.pump()

    def test_tap_starts_existing_live_then_ends_and_mutes(self):
        self.send(True,False)
        self.bar.start.assert_called_once_with(command=True)
        self.p.end.assert_not_called()
        self.send(True,False)
        self.p.end.assert_called_once_with()
        self.p.actions.set.assert_not_called()
        self.p.spoken.set.assert_not_called()
        self.p.provider.select.assert_not_called()

    def test_prior_dictation_consent_does_not_authorize_video(self):
        local_flags.save(self.folder/'command-voice.txt',True)
        self.confirm.return_value = False
        self.send(True,False)
        self.confirm.assert_called_once_with(keys.DEFAULT,False,True)
        self.bar.start.assert_not_called()
        self.assertFalse(keys.live_choice(False,True).exists())

    def test_confirmation_is_per_mode_and_provider(self):
        self.send(True,False)
        self.p.stop = None
        self.send(True,False)
        self.confirm.assert_called_once()
        self.p.stop = None
        self.p.actions.get.return_value = True
        self.send(True,False)
        self.confirm.assert_called_with(keys.DEFAULT,True,True)
        self.p.stop = None
        self.p.provider.claude = False
        self.send(True,False)
        self.confirm.assert_called_with(keys.DEFAULT,True,False)
        self.assertEqual(self.confirm.call_count,3)

    def test_mode_switch_during_disclosure_aborts(self):
        def change(*args):
            self.p.actions.get.return_value = True
            return True
        self.confirm.side_effect = change
        self.send(True,False)
        self.bar.start.assert_not_called()
        self.assertFalse(keys.live_choice(False,True).exists())

    def test_opening_prompt_consumes_queued_presses(self):
        self.send(True,False,True,False)
        self.bar.start.assert_called_once()
        self.p.end.assert_not_called()

    def test_hold_repeat_and_release_never_end_session(self):
        local_flags.save(keys.live_choice(False,True),True)
        self.send(True,True,True,False)
        self.bar.start.assert_called_once()
        self.p.end.assert_not_called()
        self.send(True,True,False)
        self.p.end.assert_called_once()

    def test_connecting_muted_and_waiting_for_review_can_stop(self):
        self.p.stop = threading.Event()
        self.p.win.grab_current.return_value = object()
        for source in (None,Mock()):
            self.p.source=source
            self.send(True,False)
        self.assertEqual(self.p.end.call_count,2)
        self.bar.start.assert_not_called()

    def test_no_hijacking_other_sessions(self):
        self.p.stop = threading.Event()
        for name in ('local','testing','goals_only'):
            with patch.object(self.p,name,True):
                self.send(True,False)
        self.p.stop.set()
        self.send(True,False)
        self.p.end.assert_not_called()
        self.bar.start.assert_not_called()

    def test_locked_modal_mcp_or_goal_work_never_starts(self):
        self.unlocked.return_value = False
        self.send(True,False)
        self.unlocked.return_value = True
        for obj, attr in ((self.p,'agent'),(self.p,'typing_cancel'),(self.p,'page'),
                         (self.p.proactive,'listener'),(self.p.proactive,'running'),
                         (self.p.provider,'testing'),(self.bar.target,'tracking')):
            with patch.object(obj,attr,object()):
                self.send(True,False)
        self.p.win.grab_current.return_value = object()
        self.send(True,False)
        self.confirm.assert_not_called()
        self.bar.start.assert_not_called()

    def test_no_old_stop_can_reopen_live(self):
        self.send(True,False,age=2)
        self.bar.restart_after=time.monotonic()-.05
        self.send(True,False,age=.1)
        self.bar.start.assert_not_called()

    def test_shortcut_choice_and_reset(self):
        self.assertEqual(keys.read(),keys.DEFAULT)
        keys.save('Off')
        self.assertEqual(keys.read(),'Off')
        self.hotkey.name='Off'
        self.send(True,False)
        self.bar.start.assert_not_called()
        local_flags.save(keys.live_choice(False,True),True)
        self.q.dispatch('quickReset')
        self.assertFalse(local_flags.enabled(keys.live_choice(False,True)))

    def test_close_unregisters_hotkey(self):
        self.q.close()
        self.hotkey.close.assert_called_once()
