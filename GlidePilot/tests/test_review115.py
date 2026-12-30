"""Regression cases from the build 115 review. Synthetic speech, desktop and API replies only."""
import asyncio
import time
import unittest
from unittest.mock import call, patch

import goal_context
import test_build115
import test_claude
import test_menu_bar
import test_public_lookup
from intent import VoiceEnd
from test_action_sequence import click, key, step


class PrivateQuestions(unittest.IsolatedAsyncioTestCase):
    LOCAL = ('What does the latest email say?', 'Who sent the latest message?', 'Tell me what the latest reply says',
             'What meetings do I have today?', 'When is the meeting today?', 'Is the current tab muted?',
             'What did Anna say today about the contract?', 'What is the latest result in the terminal?',
             'What time is the appointment with Dr Smith tomorrow?', 'What is the current page about?',
             'Where did we go today?', 'Which windows are open right now?', 'What does the latest message from OpenAI say?',
             'Look up Peter in the staff list', 'Look up the extension for Anna in the spreadsheet')
    PUBLIC = ('What is the weather today', 'Search the web for lunar eclipses', 'Is there a Codex reset tonight?',
              'What is the latest stable version of Python?', 'Is there a Soundcore app for Mac',
              'Any news today about OpenAI?')


    async def test_name_and_business_topic_never_reach_the_provider(self):
        t = test_public_lookup.Integration()
        t.enterContext, t.addCleanup = self.enterContext, self.addCleanup
        t.setUp()
        t.s.actions, t.s.goal = True, goal_context.Goal()
        await t.connect()
        t.hear('What did Anna say today about the contract?')
        t.model.side_effect=[test_claude.answer('No visible answer.')]
        await t.start()
        t.s.screen.get.assert_called()
        t.request.assert_not_awaited()


class EndAndMute(unittest.TestCase):
    TALK = 'and then the whole layout should follow that idea too ' * 11

    def ends(self, *packets):
        v, last = VoiceEnd(), None
        for at, text, changed in packets:
            v.hear(text, at, last, changed)
            last = at
        return v.due is not None

    def test_after_long_speech(self):
        for gap, reply in ((1.4, False), (1.4, True), (2.0, True), (2.4, False)):
            with self.subTest(gap=gap, reply=reply):
                self.assertTrue(self.ends((0, self.TALK, True), (gap, 'End and mute', reply)))

    def test_natural_lead_ins(self):
        for text in ('Cool, end and mute', 'Perfect, end and mute', 'Hey GlidePilot, end and mute',
                     'Computer, stop sharing', 'So end and mute', 'End and mute please GlidePilot'):
            with self.subTest(text=text):
                self.assertTrue(self.ends((0, text, True)))

    def test_still_not_a_shutdown(self):
        for text in ("Don't end and mute", 'Type end and mute', 'How do I end the session', 'End the session in Zoom',
                     'Mute the video', 'Fix the end and mute problem', 'End and mute is broken'):
            with self.subTest(text=text):
                self.assertFalse(self.ends((0, text, True)))
        self.assertFalse(self.ends((0, 'Type ' + 'x' * 600 + ' end and mute', True)))
        self.assertFalse(self.ends((0, self.TALK + "please don't", True), (1.6, 'mute', True)))


class LiveSpeech(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = test_claude.Client.asyncSetUp
    hear = test_claude.Client.hear
    utterance = test_claude.Client.utterance
    start = test_claude.Client.start

    async def test_delegation_repairs_missing_timer_but_cannot_report_early_success(self):
        self.utterance(EndAndMute.TALK)
        self.s.last_input=time.monotonic()-1.5
        self.hear('Cool, end and mute')
        self.assertIsNotNone(self.c.voice_end.due)
        self.c.voice_end.due=None
        await self.start()
        self.assertFalse(self.c.stop.is_set())
        self.c.check_voice_end(time.monotonic()+2)
        self.assertTrue(self.c.stop.is_set())
        self.assertNotIn(call('shutdown',True),self.c.report.call_args_list)
        self.api.assert_not_awaited()

    async def test_missing_local_burst_uses_whole_delegated_command(self):
        self.utterance('End and mute')
        self.c.voice_end=VoiceEnd()
        await self.start()
        self.c.check_voice_end(time.monotonic()+2)
        self.assertTrue(self.c.stop.is_set())
        self.api.assert_not_awaited()

    async def test_delegation_cannot_override_negation(self):
        self.utterance('End and mute')
        self.c.voice_end.words="Please don't end and mute"
        self.c.voice_end.due=None
        await self.start()
        self.c.check_voice_end(time.monotonic()+2)
        self.assertFalse(self.c.stop.is_set())
        self.assertTrue(any(c.args[0]=='blocked' and 'Still sharing' in c.args[1]
                            for c in self.c.report.call_args_list))
        self.api.assert_not_awaited()

    async def test_aside_visible_then_cleared_on_split_scroll(self):
        self.utterance('Hey Sam, open Search')
        self.c.check_attention(time.monotonic()+4)
        self.assertIn(call('aside',True),self.c.report.call_args_list)
        self.utterance('Scroll',' down')
        self.assertIn(call('aside',False),self.c.report.call_args_list)
        self.assertFalse(self.c.aside)
        self.assertNotIn('Sam',self.c.claude.request)

    @unittest.skipUnless(hasattr(test_menu_bar,'ui'),'macOS overlay')
    def test_overlay_keeps_mic_and_stop_state(self):
        t=test_menu_bar.MenuTests()
        t.setUp()
        p=t.live()
        p.aside=True
        display=test_menu_bar.ui.state(p)
        self.assertIn('GlidePilot',display.title)
        self.assertEqual(display.primary,'End & mute')
        p.source.mic.muted=True
        self.assertEqual(test_menu_bar.ui.state(p).title,'Mic muted')


class InterruptedAction(unittest.IsolatedAsyncioTestCase):
    setUp = test_build115.Dispatch.setUp
    request = test_build115.Dispatch.request

    async def interrupted(self, action):
        t = self.t
        await self.request('Do the first thing')
        real = t.s.controls.run

        def talk(*a, **k):
            result = real(*a, **k)
            t.speech('Okay good')
            return result
        with patch.object(t.s.controls, 'run', side_effect=talk):
            t.f.send(action)
            await asyncio.gather(*list(t.c.work))
        self.assertTrue(t.s.goal.unresolved)

    async def test_navigation_works_again_on_a_new_request(self):
        for chord in ('cmd+w', 'cmd+[', 'cmd+r'):
            with self.subTest(chord=chord):
                await self.interrupted(key(chord))
                await self.request('Look at the page')
                await self.request('Do that navigation')
                self.assertEqual((await self.t.f.run_plan(key(chord)))['status'], 'delivered')

    async def test_fresh_field_click_and_search_return(self):
        await self.interrupted(click())
        await self.request('Click the search field')
        self.assertEqual((await self.t.f.run_plan(click()))['status'],'delivered')
        self.t.f.k.field['AXSubrole']='AXSearchField'
        await self.interrupted(key('enter'))
        await self.request('Press Return')
        self.assertEqual((await self.t.f.run_plan(key('enter')))['status'],'delivered')

    async def test_send_button_requires_bound_confirmation(self):
        await self.interrupted(click())
        self.t.f.k.field.update(AXRole='AXButton',AXTitle='Send')
        self.t.s.live_reviews=True
        approval=self.enterContext(patch('live_permissions.request',side_effect=[False,True]))
        await self.request('Click Send')
        out=await self.t.f.run_plan(click())
        self.assertEqual(out['status'],'blocked')
        self.assertIn('Send',str(approval.call_args))
        await self.request('Confirm click')
        self.assertEqual((await self.t.f.run_plan(click()))['status'],'delivered')

    async def test_payment_return_no_implicit_or_stale_confirmation(self):
        await self.interrupted(key('enter'))
        self.t.f.k.field.update(AXTitle='Pay',AXSubrole='AXSearchField')
        self.t.s.live_reviews=True
        def stale(*args):
            self.t.f.v.image.paste('blue',(0,0,*self.t.f.v.image.size))
            return True
        approval=self.enterContext(patch('live_permissions.request',side_effect=stale))
        await self.request('Press Return')
        out=await self.t.f.run_plan(key('return'))
        self.assertEqual(out['status'],'blocked')
        self.assertIn('Pay',str(approval.call_args))
        self.t.f.v.image.paste('black',(0,0,*self.t.f.v.image.size))
        await self.request('Confirm return')
        self.assertEqual((await self.t.f.run_plan(key('enter')))['status'],'blocked')
        self.assertEqual(self.t.f.k.steps(),['enter'])

    async def test_no_replay_with_old_view_and_fresh_multi_action(self):
        await self.interrupted(key('cmd+w'))
        self.assertTrue(self.t.s.goal.repeated(key('cmd+w'),self.t.s.view))
        await self.request('Close the tab')
        g,v=self.t.s.goal,self.t.s.view
        from dataclasses import replace
        self.assertIsInstance(g.recover(key('cmd+w'),replace(v,captured=0),v.generation),str)
        self.assertIsInstance(g.recover(key('cmd+w'),v,v.generation+1),str)
        self.assertEqual((await self.t.f.run_plan(key('cmd+w'),key('cmd+t')))['status'],'delivered')
        self.assertEqual(self.t.f.k.steps(),['cmd+w','cmd+w','cmd+t'])

    async def test_no_input_sent_preserves_original_receipt(self):
        from visual_loop import NotDispatched
        await self.interrupted(key('cmd+w'))
        await self.request('Close this tab')
        with patch.object(self.t.s.controls,'run',return_value=NotDispatched('No input sent.')):
            await self.t.f.run_plan(key('cmd+w'))
        self.assertTrue(self.t.s.goal.unresolved)
        self.assertEqual(self.t.f.k.steps(),['cmd+w'])

    async def test_typing_is_still_never_repeated(self):
        await self.interrupted(step('type', text='example'))
        await self.request('Try again')
        self.assertEqual((await self.t.f.run_plan(step('type', text='example')))['status'], 'blocked')


if __name__ == '__main__':
    unittest.main()
