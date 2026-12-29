"""Offline Quick Command continuity and passive reference checks."""
import threading
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import action_provider
from display_map import DesktopMap
from quick_voice import CommandSource, LiveError
import quick_context as context


class References(TestCase):
    def setUp(self):
        self.scope = DesktopMap(((12, True, (0, 0, 1920, 1080)),
                                 (9, False, (-1280, -720, 1280, 720))))
        self.recent = context.Recent()
        self.driver = Mock(own_pid=99)
        self.driver.workspace.frontmostApplication.return_value.processIdentifier.return_value = 42
        self.driver.windows.return_value = [dict(kCGWindowOwnerPID=42, kCGWindowNumber=11,
            kCGWindowLayer=0, kCGWindowBounds=dict(X=0, Y=0, Width=700, Height=600))]
        self.position(-640, -360)
        self.enterContext(patch('quick_voice.unlocked',return_value=True))

    def position(self, x, y):
        self.driver.q.CGEventGetLocation.return_value = SimpleNamespace(x=x, y=y)

    def source(self, control=False, claude=False, key='fake'):
        s = CommandSource(self.driver, self.scope, (1, 'test'), control, Mock(), threading.Event())
        self.addCleanup(s.close)
        if claude:
            s.claude_model = action_provider.OPUS
            s.claude_key = "sk-ant-" + "fake"*9
        s.bind(self.recent, (key, ''))
        return s

    def test_reference_is_optional_and_expires_with_turn(self):
        a,b = dict(xy=[200,200]),dict(xy=[700,700])
        row = context.summary(dict(input="What is this?"), [], "", a)
        self.assertEqual(context.reference("Circle it instead",b,[row]),a)
        self.assertEqual(context.reference("And this?",b,[row]),b)
        self.assertIsNone(context.reference("Circle it",b,[]))
        self.assertIsNone(context.reference("Give a full tour",b,[row]))
        self.assertIsNone(context.reference("same",b,[dict(request="unrelated")]))
        self.assertIsNone(context.summary(dict(input="password is secret"), [], "", a))

    def test_window_without_ax(self):
        self.assertEqual(context.window(self.driver), (42, 11))
        self.driver.foreground.assert_not_called()
        self.driver.front_window.assert_not_called()
        self.assertFalse(self.driver.ax.mock_calls)

    def test_offset_above_and_left_display(self):
        self.assertEqual(context.pointer(self.driver,self.scope),dict(display=9,xy=[200,200]))
        self.position(960,540)
        self.assertEqual(context.pointer(self.driver,self.scope),dict(display=12,xy=[700,700]))

    def test_gap_or_no_event_is_not_a_target(self):
        self.position(-500,20)
        self.assertIsNone(context.pointer(self.driver,self.scope))
        self.driver.q.CGEventCreate.side_effect=RuntimeError
        self.assertIsNone(context.pointer(self.driver,self.scope))

    def test_limited_history_and_independent_expiry(self):
        with patch('quick_context.time.monotonic') as clock:
            for i in range(4):
                clock.return_value = i
                self.recent.add('scope', dict(request=str(i)))
            self.assertEqual(len(self.recent.take('scope')),3)
            clock.return_value = 301
            self.assertEqual(self.recent.take('scope'),[dict(request='2'),dict(request='3')])
            clock.return_value = 303
            self.assertEqual(self.recent.take('scope'),[])
            self.assertIsNone(self.recent.scope)

    def test_do_not_retain_secrets_long_fragments_or_chat(self):
        for value in ['sk-proj-example', 'password is example', 'real-secret', 'x'*490]:
            self.assertIsNone(context.summary(dict(input=value), [], ('real-secret','other')))
        self.assertIsNone(context.summary(dict(input='Draft hello'), ['chat_prepare'], ''))
        self.assertIsNone(context.summary(dict(input='help', output='Bearer abcdef12345678911111'), [], ''))

    def test_owner_boundaries(self):
        for changes in [dict(control=True),dict(claude=True),dict(key='different')]:
            self.recent.add(self.source().context_scope,dict(request='first'))
            self.assertFalse(self.source(**changes).previous)
            self.assertFalse(self.source().previous)
        self.recent.add(self.source().context_scope,dict(request='same'))
        self.driver.windows.return_value[0]['kCGWindowNumber'] += 1
        self.assertFalse(self.source().previous)

    def test_worker_and_voice_get_reference_without_enabling_control(self):
        for claude in [True, False]:
            self.recent.add(self.source(claude=claude).context_scope,dict(request='circle Export'))
            s = self.source(claude=claude)
            options = s.session()
            worker = s.claude_options if claude else options['delegation']['responses']
            for prompt in [worker['instructions'],options['instructions']]:
                self.assertIn('circle Export', prompt)
                self.assertIn('untrusted reference', prompt)
                self.assertIn('[200,200]', prompt)
            if claude:
                self.assertNotIn('circle Export',worker['instructions'][:s.claude_prefix])
            self.assertEqual([t['name'] for t in worker['tools']],['mac_guidance'])
            self.assertFalse(s.actions)

    def test_focus_changed_before_offer_or_release(self):
        self.recent.add(self.source().context_scope,dict(request='yellow balloon'))
        s=self.source()
        self.driver.windows.return_value=[]
        s.online=True
        s.capture_done.set()
        s.sent_at=s.last_input=1
        with self.assertRaises(LiveError):
            s.release(Mock(transcripts=dict(input='again')),3)
        self.assertFalse(s.released)
        self.assertNotIn('yellow balloon',s.session()['instructions'])

    def test_no_retention_when_disabled(self):
        s=self.source()
        s.bind(None, ('fake',''))
        self.assertFalse(s.context_scope)
        self.assertIsNotNone(s.point)
