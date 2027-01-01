"""Offline regressions for ordinary Live actions with reviews enabled."""
import unittest
from collections import UserList
from unittest.mock import Mock, patch

import live_permissions as lp
import test_build115 as history
import test_review_consent as consent
import test_voice_actions as voice
import test_workspace_control as workspace
from test_action_sequence import click, key
from test_build115 import wheel


try:
    from Foundation import NSArray
    children = NSArray.arrayWithArray_
except ImportError:
    children = UserList


class Live(unittest.IsolatedAsyncioTestCase):
    setUp = consent.Consent.setUp
    asyncSetUp = consent.Consent.asyncSetUp
    request = consent.Consent.request
    tool = consent.Consent.tool
    prompt = consent.Consent.prompt
    checkout = voice.VoiceActions.checkout
    ask = voice.VoiceActions.ask
    reply = voice.VoiceActions.reply

    async def test_native_navigation_needs_no_second_model(self):
        self.s.review_check = Mock(return_value='unknown')
        with patch.object(lp, 'request', return_value=False) as panel:
            for title, role, sub in [('YouTube', 'AXRadioButton', 'AXTabButton'),
                                     ('Zoom', 'AXButton', 'AXZoomButton'),
                                     ('Back', 'AXButton', ''), ('Next', 'AXButton', '')]:
                self.field.update(AXTitle=title, AXRole=role, AXSubrole=sub)
                self.assertTrue(lp.permit(self.s, click(), lambda: True), title)
        panel.assert_not_called()
        self.s.review_check.assert_not_called()

    async def test_tab_group_with_no_subrole(self):
        self.field.update(AXTitle='YouTube', AXRole='AXRadioButton', AXParent='tabs')
        def read(el, k, out):
            if el == 'tabs' and k == 'AXRole':
                return 0, 'AXTabGroup'
            return self.t.f.k.read(el, k, out)
        self.s.driver.ax.AXUIElementCopyAttributeValue.side_effect = read
        self.s.review_check = Mock(return_value='unknown')
        self.assertIsNone(lp.target(self.s, click()))
        self.s.review_check.assert_not_called()

    async def test_consequences_and_conflicting_hint_still_checked(self):
        self.s.review_check = Mock(return_value='pay')
        self.field.update(AXTitle='Next', AXHelp='Place your order')
        self.assertEqual(lp.target(self.s, click()).effect, 'pay')
        self.s.review_check.assert_called_once()
        self.field.update(AXTitle='Delete', AXSubrole='AXTabButton', AXHelp='')
        self.assertEqual(lp.target(self.s, click()).effect, 'delete')

    async def test_unrelated_shortcuts_do_not_require_a_standard_window_for_consent(self):
        self.s.driver.front_window.side_effect = RuntimeError('No standard window')
        for text in ('cmd+l', 'cmd+tab', 'escape'):
            self.assertIsNone(lp.target(self.s, key(text)))

    async def test_finder_bin_shortcut_requires_specific_confirmation_in_any_order(self):
        self.s.driver.foreground.return_value = (100, 'Finder')
        for text in ('cmd+shift+delete', 'delete+cmd+shift', 'cmd+backspace+shift'):
            target = lp.target(self.s, key(text))
            self.assertTrue(target.specific and target.bin_action)

    async def test_context_menu_can_open_on_unlabelled_canvas(self):
        self.t.d.ax.AXUIElementCopyElementAtPosition.return_value = (1, None)
        self.t.f.model_effect = 'routine'
        action = dict(click(), kind='right_click')
        self.assertEqual((await self.t.f.run_plan(action))['status'], 'delivered')
        self.assertEqual(len(self.t.f.v.posts), 3)

    async def test_simple_yes_uses_existing_single_use_answer(self):
        self.s.review_check = Mock(return_value='unknown')
        await self.prompt('Yes.')
        await self.tool(lp.ANSWER, dict(allow=True, reply='Yes.'))
        await self.tool(lp.ANSWER, dict(allow=True, reply='Yes.'))
        self.assertEqual(len(self.t.f.v.posts), 3)
        self.s.review_check.assert_not_called()

    async def test_qualified_answer_still_needs_independent_check(self):
        self.s.review_check = Mock(return_value='deny')
        await self.prompt('Yes, but wait.')
        await self.tool(lp.ANSWER, dict(allow=True, reply='Yes, but wait.'))
        self.assertFalse(self.t.f.v.posts)
        self.s.review_check.assert_called_once()

    def native_checkout(self):
        values = self.checkout()
        ax = self.s.driver.ax.AXUIElementCopyAttributeValue
        old = ax.side_effect
        def read(el, k, out):
            code, value = old(el, k, out)
            if isinstance(value, list):
                value = children(value)
            return code, value
        ax.side_effect = read
        return values

    async def ask_payment(self, answer):
        values = self.native_checkout()
        review = await self.ask(click(), answer, effect='pay', commitment_target='Example Store',
                                commitment_text='USD 25')
        self.assertEqual(review.question, 'Pay USD 25 to Example Store?')
        return values

    async def test_native_checkout_short_yes_one_use(self):
        await self.ask_payment('Yes.')
        await self.reply('Yes.')
        self.assertIsNone(self.s.pending_review)
        await self.reply('Yes.')
        self.assertEqual(len(self.t.f.v.posts), 3)
        self.s.review_check.assert_not_called()

    async def test_caption_dash_on_short_yes(self):
        await self.ask_payment('Yes—')
        await self.reply('Yes')
        self.assertEqual(len(self.t.f.v.posts), 3)

    async def test_no_truncated_approval(self):
        await self.ask_payment('Yes—but wait')
        await self.reply('Yes')
        self.assertFalse(self.t.f.v.posts)

    async def test_native_checkout_short_yes_changed_total(self):
        values = await self.ask_payment('Yes')
        values['total'] = 'USD 250'
        await self.reply('Yes')
        self.assertFalse(self.t.f.v.posts)

    async def test_native_checkout_no_is_final(self):
        await self.ask_payment('No.')
        await self.tool(lp.ANSWER, dict(allow=False, reply='No.'))
        await self.reply('Yes')
        self.assertIsNone(self.s.pending_review)
        self.assertFalse(self.t.f.v.posts)

    async def test_native_checkout_matching_confirmation(self):
        self.native_checkout()
        words = 'Pay 25 US dollars to Example Store'
        review = await self.ask(click(), words, effect='pay', commitment_target='Example Store',
                                commitment_text='USD 25')
        self.assertIn('Example Store', review.question)
        await self.reply(words)
        self.assertEqual(len(self.t.f.v.posts), 3)
        self.s.review_check.assert_called_once_with('payment', dict(recipient='Example Store', reply=words))

    async def test_native_checkout_rechecks_amount_after_voice(self):
        values = self.native_checkout()
        words = 'Pay 25 US dollars to Example Store'
        review = await self.ask(click(), words, effect='pay', commitment_target='Example Store',
                                commitment_text='USD 25')
        self.assertIn('USD 25', review.question)
        values['total'] = 'USD 250'
        await self.reply(words)
        self.assertFalse(self.t.f.v.posts)

    async def test_native_recipient_is_bound(self):
        def read(el, k, out):
            if k == 'AXFocusedWindow':
                return 0, 'compose'
            if el == 'compose' and k == 'AXChildren':
                return 0, children(['address'])
            if el == 'address':
                return 0, dict(AXRole='AXTextField', AXTitle='To', AXValue='Sam').get(k)
            return self.t.f.k.read(el, k, out)
        self.s.driver.ax.AXUIElementCopyAttributeValue.side_effect = read
        self.assertEqual(lp.target(self.s, click()).recipient, 'Sam')


class SystemSurface(unittest.TestCase):
    setUp = workspace.Workspace.setUp
    plan = workspace.Workspace.plan
    surface = workspace.Workspace.surface
    run_step = workspace.Workspace.run_step

    def action(self):
        action = self.surface()
        action['kind'] = 'right_click'
        self.s.live_reviews = True
        self.s.declaration = {'effect': 'routine'}
        return action

    def test_open_dock_menu_without_app_window(self):
        self.assertIn('Delivered', self.run_step(self.action(), ''))
        self.assertEqual(self.d.q.CGEventPost.call_count, 3)

    def test_impostor_still_rejected(self):
        action = self.action()
        self.d.running.runningApplicationWithProcessIdentifier_.return_value.bundleIdentifier.return_value = 'other'
        self.run_step(action, '')
        self.d.q.CGEventPost.assert_not_called()


class Scroll(unittest.IsolatedAsyncioTestCase):
    setUp = history.Dispatch.setUp
    request = history.Dispatch.request

    async def test_changed_page_before_first_scroll_then_no_progress(self):
        await self.request('Scroll down')
        t = self.t
        t.f.v.image.paste('red', (0, 0, *t.f.v.image.size))
        out = await t.f.run_plan(wheel(), wheel())
        self.assertIn('No further scroll progress.', out['result'])
        self.assertEqual(t.d.q.CGEventCreateScrollWheelEvent.call_count, 1)

    def floating(self):
        rows = self.t.d.windows.side_effect
        panel = dict(kCGWindowNumber=88, kCGWindowOwnerPID=101, kCGWindowLayer=3,
                     kCGWindowBounds=dict(X=-800, Y=240, Width=600, Height=340))
        self.t.d.windows.side_effect = lambda: [panel, *rows()]
        return panel

    async def test_scroll_visible_floating_panel_above_another_app(self):
        self.floating()
        await self.request('Scroll the practice list')
        out = await self.t.f.run_plan(wheel(), wheel())
        self.assertIn('No further scroll progress.', out['result'])
        self.assertEqual(self.t.d.q.CGEventCreateScrollWheelEvent.call_count, 1)

    async def test_replaced_floating_panel_stops_before_first_wheel(self):
        panel = self.floating()
        await self.request('Scroll the practice list')
        panel['kCGWindowNumber'] = 89
        await self.t.f.run_plan(wheel(), wheel())
        self.t.d.q.CGEventCreateScrollWheelEvent.assert_not_called()

    async def test_changed_focus_before_first_scroll(self):
        await self.request('Scroll down')
        self.t.d.foreground.return_value = (700, 'Different')
        await self.t.f.run_plan(wheel(), wheel())
        self.t.d.q.CGEventCreateScrollWheelEvent.assert_not_called()
