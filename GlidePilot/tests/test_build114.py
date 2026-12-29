"""Incident regressions using synthetic screens, disposable goals and fake APIs only."""
import json
import time
import unittest
from unittest.mock import Mock, patch

import intent
import mac_actions
import public_lookup
import test_claude
import test_goal_context
import test_public_lookup
import visual_loop
from test_action_sequence import click, key, step
from test_claude import answer, tool


class Conversation(unittest.TestCase):
    def test_status_is_not_an_address(self):
        for phrase in ("Okay, it’s open", "Okay, it's open", "Actually open Safari",
                       "Maybe open Outlook", "Well can you check the settings",
                       "Get me the latest headlines", "Bring me to Outlook"):
            for split in range(1,len(phrase)):
                gate = intent.Attention()
                self.assertEqual(gate.hear(phrase[:split],0,False),phrase[:split])
                self.assertEqual(gate.hear(phrase[split:],.3,False),phrase[split:])
                self.assertEqual(gate.hear('Check in the settings',2,False),'Check in the settings')

    def test_real_aside_then_desktop_command(self):
        for command in ('Check in the settings','Open Calculator','Clear the circle'):
            gate = intent.Attention()
            self.assertIsNone(gate.hear('Sam, can you open it?',0,False))
            self.assertIsNone(gate.hear('Yes',2,False))
            self.assertEqual(gate.hear(command,4,False),command)

    def test_public_product_only(self):
        topic = public_lookup.Topic()
        topic.words = 'But T3 Code can Codex and Claude Code work together'
        self.assertEqual(topic.decide(),('public','Can Codex and Claude Code work together in T3 Code?'))
        for phrase in ("What makes our private code special?", "What makes T3 Code special? Don't search.",
                       "What makes T3 Code special in my account?", "Can you open T3 Code?"):
            topic.words = phrase
            self.assertNotEqual(topic.decide()[0],'public')

    def test_web_option_without_navigation(self):
        driver = Mock()
        driver.workspace.runningApplications.return_value = []
        with patch('mac_actions.resolve_app',return_value=None):
            result = mac_actions.open_app(driver,'Outlook',Mock(),lambda:True)
        self.assertIsInstance(result,visual_loop.NotDispatched)
        self.assertIn('https://outlook.office.com/',result)
        self.assertIn('https://outlook.live.com/',result)
        driver.activate.assert_not_called()


class Dispatch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.t = t = test_goal_context.Ownership()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)

    async def request(self,words):
        self.t.speech(words)
        self.t.delegate()
        await self.t.f.run_plan(step('observe'))

    async def test_failed_preflight_does_not_poison_launch_or_settings(self):
        t = self.t
        await self.request('Maybe close and reopen the app')
        t.d.input_allowed.side_effect = lambda pid=None,**kwargs:pid is None
        result = await t.f.run_plan(click(),step('observe'))
        self.assertIn('No input sent',result['result'])
        self.assertFalse(t.s.goal.unresolved)
        self.assertFalse(t.f.v.posts)
        t.d.input_allowed.side_effect = None
        await self.request('Launch T3 Code')
        with patch('mac_actions.open_app',return_value='Active app: One pure canvas') as launch:
            result = await t.f.run_plan(step('open_app','One pure canvas'),step('observe'))
            self.assertEqual(result['status'],'delivered')
            launch.assert_called_once()
        await self.request('Check in the settings')
        with patch.object(t.s.controls.windows,'perform',return_value='Verified focus window.'):
            await t.f.run_plan(step('focus_window','One pure canvas'),key('cmd+,'),step('observe'))
        self.assertEqual(t.f.k.steps(),['cmd+comma'])

    async def test_preflight_after_input_is_still_partial(self):
        t = self.t
        await self.request('Select the two visible buttons')
        with patch('visual_loop.mouse',side_effect=['Delivered click. Check the result.',
                                                   visual_loop.NotDispatched('Target blocked.')]):
            result = await t.f.run_plan(click(250),click(750))
        self.assertIn('Partial effects',result['result'])
        self.assertTrue(t.s.goal.unresolved)

    async def test_zero_steps_does_not_clear_unknown_input(self):
        await self.request('Use the app')
        with patch('visual_loop.mouse',side_effect=RuntimeError('lost reply')):
            result = await self.t.f.run_plan(click(),step('observe'))
        self.assertIn('Partial effects',result['result'])
        self.assertTrue(self.t.s.goal.unresolved)

    async def offer(self,question):
        await self.request('Review this build')
        self.t.event('session.output_transcript.delta',delta=question)
        await self.request('Yeah')

    async def test_single_proposal_context(self):
        await self.offer('It is pending. Shall I send a request for a findings-only review of build 113, with no code changes?')
        goal = self.t.s.goal
        self.assertFalse(goal.ambiguous)
        self.assertIn('findings-only',goal.context())
        self.assertFalse(self.t.f.v.posts)

    async def test_changed_proposal_target(self):
        await self.offer('Shall I send the findings request to the reviewer?')
        self.t.f.v.image.paste('red',(0,0,500,500))
        await self.t.f.run_plan(step('observe'))
        self.assertEqual((await self.t.f.run_plan(click()))['status'],'blocked')
        self.assertFalse(self.t.f.v.posts)

    async def test_no_permission_from_a_choice_or_a_stale_reply(self):
        await self.offer('Shall I send the request or save it?')
        goal = self.t.s.goal
        self.assertTrue(goal.ambiguous)
        goal.offered('Shall I send the review request?',self.t.s.view)
        with patch('goal_context.time.monotonic',return_value=time.monotonic()+50):
            goal.response('Yeah')
        self.assertTrue(goal.ambiguous)
        self.assertIsNone(goal.accepted)


class Research(unittest.IsolatedAsyncioTestCase):
    async def test_actual_public_query_excludes_private_thread(self):
        t = test_public_lookup.Integration()
        t.enterContext = self.enterContext
        t.addCleanup = self.addCleanup
        t.setUp()
        t.s.actions = True
        await t.connect()
        t.hear("Okay, so what makes T3 Code special? I've got it open here now on the normal GlidePilot thread")
        await t.start()
        t.request.assert_awaited_once()
        self.assertEqual(t.request.await_args.args[0],'What are the distinctive features of T3 Code?')
        t.s.screen.get.assert_not_called()
        self.assertFalse(t.v.posts)


class Routing(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = test_claude.Client.asyncSetUp
    hear = test_claude.Client.hear
    start = test_claude.Client.start
    utterance = test_claude.Client.utterance
    live_reply = test_claude.Client.live_reply
    sent = test_claude.Client.sent

    async def test_keep_account_and_browser_refinements(self):
        self.api.return_value = answer('The app is missing.')
        for i,words in enumerate(('Open Outlook','For work, not for home','On Safari')):
            self.live_reply('Ready.')
            self.utterance(words)
            await self.start(str(i))
        context = json.loads(self.api.call_args.kwargs['messages'][0]['content'][0]['text'])
        self.assertEqual(context['active_goal_untrusted'],'Open Outlook')
        self.assertEqual(context['earlier_followups_untrusted'],['For work, not for home'])
        self.assertEqual(context['latest_request'],'On Safari')
        self.assertFalse(self.f.v.posts)

    async def test_promise_after_inspection_gets_one_decision(self):
        self.api.side_effect = [tool('mac_control',dict(actions=[step('observe','Screen')])),
                                answer("I'll check now."),answer("The app is already visible.")]
        await self.start()
        self.assertEqual(self.api.await_count,3)
        self.assertEqual(self.sent()[-1]['content'],'The app is already visible.')
        self.assertFalse(self.f.v.posts)

    async def test_promise_after_click_cannot_replay(self):
        self.api.side_effect = [tool('mac_control',dict(actions=[click()])),answer("I'll check now.")]
        await self.start()
        self.assertEqual(self.api.await_count,2)
        self.assertEqual(len(self.f.v.posts),3)
