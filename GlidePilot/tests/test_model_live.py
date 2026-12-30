"""Synthetic model decisions. No network, physical input, stored secrets or real screenshots."""
import asyncio
import json
import time
import unittest
from dataclasses import replace
from unittest.mock import call, Mock, patch

import action_sequence
import goal_context
import live_permissions
import public_lookup as web
import test_public_lookup
import test_claude
import test_build115
import test_review115
from test_action_sequence import click,key,step
from keyboard_sequence import keyboard_args


class ModelSearch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        test_public_lookup.Integration.setUp(self)
        self.s.live_reviews=True
    connect=test_public_lookup.Integration.connect
    hear=test_public_lookup.Integration.hear
    start=test_public_lookup.Integration.start

    def send(self,name,args):
        item=dict(type='function_call',name=name,arguments=json.dumps(args),call_id='testing'+str(len(self.s.calls)))
        self.c.message(json.dumps(dict(type='response.event',event=dict(type='response.output_item.done',item=item))))

    async def test_both_schemas_and_settings(self):
        import action_provider
        for claude in (False,True):
            for enabled in (True,False):
                for actions in (True,False):
                    self.s.actions=actions
                    self.s.goal=goal_context.Goal() if actions else None
                    self.s.claude_model=action_provider.SONNET if claude else None
                    self.s.claude_key=test_claude.KEY
                    self.s.research=web.Research(enabled)
                    session=self.s.session()
                    w=self.s.claude_options if claude else session['delegation']['responses']
                    tools={t['name']:t for t in w['tools']}
                    self.assertEqual(web.NAME in tools,enabled)
                    if enabled:
                        self.assertEqual(tools[web.NAME]['parameters']['required'],['query'])
                    self.assertEqual('mac_control' in tools,actions)
                    self.assertIn('end_live',tools)

    async def test_openai_uses_only_tool_query(self):
        await self.connect(False)
        self.request.return_value=test_public_lookup.fixture(False)
        self.hear('Could you find the latest lunar eclipse dates?')
        self.start(False)
        self.request.assert_not_called()
        self.send(web.NAME,dict(query='lunar eclipse dates'))
        await asyncio.gather(*list(self.c.work))
        self.request.assert_not_awaited()
        self.assertIsNotNone(self.s.view)
        self.send(web.NAME,dict(query='lunar eclipse dates'))
        await asyncio.gather(*list(self.c.work))
        self.request.assert_awaited_once_with('lunar eclipse dates',web.TERRA,'open-test')
        self.assertIn(call('search_query','lunar eclipse dates'),self.c.report.call_args_list)
        self.assertFalse(self.v.posts)

    async def test_desktop_observation_cannot_be_replaced_by_search(self):
        self.s.actions=True
        self.s.goal=goal_context.Goal()
        await self.connect(False)
        self.hear('What did Codex change today?')
        self.start(False)
        await self.v.step('observe')
        self.s.screen.get.assert_called()
        self.request.assert_not_awaited()

    async def test_identical_speech_different_context(self):
        await self.connect()
        self.model.side_effect=[test_claude.answer('The field shows 12.'),
                                test_claude.tool(web.NAME,dict(query='election results'))]
        for n in range(2):
            self.s.last_input=time.monotonic()-4
            self.hear('Any news on the election results?')
            self.v.image.paste(('blue','green')[n],(0,0,*self.v.image.size))
            await self.start(name=str(n))
            self.assertEqual(self.request.await_count,n)
        chat=[c.kwargs['messages'][0]['content'] for c in self.model.await_args_list]
        self.assertNotEqual(chat[0][1:],chat[1][1:])
        self.assertIn('recent',chat[1][0]['text'])
        self.assertFalse(self.v.posts)

    async def test_claude_followup_from_recent_context(self):
        await self.connect()
        self.hear('What is the forecast for Oslo?')
        await self.start()
        self.s.last_input-=4
        self.hear('And tomorrow?')
        self.model.side_effect=[test_claude.tool(web.NAME,dict(query='Oslo tomorrow'))]
        with patch('live_permissions.approve',return_value=True) as approval:
            await self.start(name='next')
            approval.assert_not_awaited()
        self.assertIn('Oslo',self.model.call_args.kwargs['messages'][0]['content'][0]['text'])
        self.assertEqual(self.request.await_args.args[0],'Oslo tomorrow')

    async def test_openai_alternate_shutdown(self):
        await self.connect(False)
        self.hear('Disconnect this GlidePilot broadcast now')
        self.start(False)
        self.send('end_live',{})
        await asyncio.gather(*list(self.c.work))
        self.assertTrue(self.c.stop.is_set())
        self.assertNotIn(call('shutdown',True),self.c.report.call_args_list)

    async def test_claude_alternate_shutdown(self):
        await self.connect()
        self.hear('Disconnect this GlidePilot broadcast now')
        self.model.side_effect=[test_claude.tool('end_live',{})]
        await asyncio.wait_for(self.start(),2)
        self.assertTrue(self.c.stop.is_set())
        self.assertNotIn(call('shutdown',True),self.c.report.call_args_list)

    async def test_speech_alone_does_not_dispatch(self):
        await self.connect()
        for text in test_review115.PrivateQuestions.LOCAL+test_review115.PrivateQuestions.PUBLIC:
            self.hear(text)
        self.model.assert_not_awaited()
        self.request.assert_not_awaited()


class QueryConsent(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.source=Mock(input_turn=1,claude_model=None,generation=1,live_reviews=True)
        self.call=Mock(source=self.source,search_key='fake')
        self.lookup=web.Research(True)
        self.lookup.topic.hear(1,'Look into the weekend race',time.monotonic())
        self.provider=self.enterContext(patch.object(web,'request',return_value=test_public_lookup.fixture(False)))
        self.reviews=[]
        def answer(kind,r):
            if kind=='local_review':
                self.reviews.append(r)
                r.answer(self.allow)
        self.source.report.side_effect=answer
        self.allow=False

    async def lookup_text(self,q):
        return await self.lookup.resolve(self.call,lambda:True,dict(query=q))

    async def test_terms_from_screen_cannot_leave_silently(self):
        for query in ('Lira Neston','gate 739','race weekend','team 9','race internalised schedule'):
            self.lookup.started=None
            await self.lookup_text(query)
            self.assertEqual(self.reviews[-1].target,query)
        self.provider.assert_not_called()

    async def test_exact_consent_one_time(self):
        self.allow=True
        await self.lookup_text('Aster Trail')
        await self.lookup_text('Different query')
        self.assertEqual(len(self.reviews),1)
        self.assertEqual(self.reviews[0].target,'Aster Trail')
        self.provider.assert_awaited_once_with('Aster Trail',web.TERRA,'fake')

    async def test_key_or_password_never_approvable(self):
        self.allow=True
        for secret in ('password demo','sk-ant-example', 'Bearer abc',
                       'token dummy','123456789','API key test','cvv 472'):
            await self.lookup_text(secret)
        self.assertFalse(self.reviews)
        self.provider.assert_not_called()

    async def test_cancellation_invalidates_approval(self):
        def interrupt(k,r):
            if k=='local_review':
                self.source.input_turn+=1
                r.answer(True)
        self.source.report.side_effect=interrupt
        await self.lookup_text('New name')
        self.provider.assert_not_called()

    def test_stale_and_split_fragments(self):
        t=web.Topic()
        t.hear(1,'Meeting ',time.monotonic()-400)
        t.hear(2,'py',time.monotonic())
        t.hear(2,'thon 3.12',time.monotonic())
        self.assertFalse(t.spoken('Meeting'))
        self.assertTrue(t.spoken('Python 3.12'))
        self.assertFalse(t.spoken('Python 3.13'))


class VoiceChoice(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=test_claude.Client.asyncSetUp
    hear=test_claude.Client.hear
    start=test_claude.Client.start
    utterance=test_claude.Client.utterance

    async def test_silence_is_only_a_hint(self):
        self.utterance('Hey Sam, open Search')
        self.c.check_attention(time.monotonic()+4)
        self.assertTrue(self.c.aside)
        self.api.assert_not_awaited()
        self.utterance('Reply to John,',' he said he wants the report')
        self.assertFalse(self.c.aside)
        self.api.return_value=test_claude.answer('Which thread?')
        await self.start()
        self.api.assert_awaited_once()
        self.assertIn('he said',str(self.api.await_args.kwargs['messages']))
        self.assertFalse(self.f.v.posts)

    async def test_stop_after_ignored_utterance(self):
        self.utterance('I was talking to him')
        self.c.check_attention(time.monotonic()+4)
        self.utterance('End',' and mute')
        self.c.check_voice_end(time.monotonic()+2)
        self.assertTrue(self.s.stop.is_set())
        self.api.assert_not_awaited()


class InterruptedGroups(unittest.IsolatedAsyncioTestCase):
    setUp=test_build115.Dispatch.setUp
    request=test_build115.Dispatch.request

    async def test_batched_navigation_aliases_and_fresh_view(self):
        await self.request('First request')
        g=self.t.s.goal
        for plan,single in [
            (action_sequence.parse(dict(actions=[key('cmd+w'),step('observe')])),key('cmd+w')),
            (action_sequence.parse(dict(actions=[step('focus_window','One pure canvas'),key('cmd+w')])),key('cmd+w')),
            (step('navigate',text='go back'),key('cmd+[')),
            (keyboard_args(dict(keys=['cmd+r','cmd+f'],text='',submit=False,app='Frontmost')),key('cmd+r'))]:
            ticket=g.reserve(plan,self.t.s.view,g.turn)
            g.interrupted_result(ticket,plan)
            self.assertTrue(g.repeated(single,self.t.s.view))
            self.assertIn('Unknown result',g.context())
            old=self.t.s.view
            self.assertIsInstance(g.recover(single,replace(old,captured=time.monotonic()),old.generation),str)
            await self.request('Would you take care of the next one?')
            self.assertIsInstance(g.recover(single,old,self.t.s.generation),str)
            self.assertEqual(g.recover(single,self.t.s.view,self.t.s.generation),[ticket])
            g.retire(ticket)

    async def test_actual_interrupted_group(self):
        await self.request('First request')
        t=self.t
        native=t.s.controls.run
        def interrupt(*args):
            result=native(*args)
            t.speech('Hold on')
            return result
        with patch.object(t.s.controls,'run',side_effect=interrupt):
            t.f.send(key('cmd+w'),step('observe'))
            await asyncio.gather(*list(t.c.work))
        self.assertTrue(t.s.goal.unresolved)
        await self.request('The next one can go as well')
        result=await t.f.run_plan(key('cmd+w'),step('observe'))
        self.assertEqual(result['status'],'delivered',result)

    async def test_repeated_write_needs_field_readback(self):
        await self.request('First request')
        g=self.t.s.goal
        write=step('type',text='abc')
        ticket=g.reserve(write,self.t.s.view,g.turn)
        g.interrupted_result(ticket,write,'field')
        await self.request('Finish this')
        v=self.t.s.view
        for value in ('abc','already abc','ab',None):
            self.t.f.k.field['AXValue']=value
            self.assertIsInstance(g.recover(write,v,v.generation,self.t.d),str)
        self.t.f.k.field['AXValue']=''
        self.assertEqual(g.recover(write,v,v.generation,self.t.d),[ticket])

    async def test_nested_submit_and_delete_need_permission(self):
        await self.request('Inspect this form')
        self.t.s.live_reviews=True
        with patch('live_permissions.request',return_value=False) as decision:
            for action in (key('enter'),key('cmd+delete'),step('chat_send'),step('file_trash')|{'source':'F8'}):
                self.assertFalse(live_permissions.permit(self.t.s,action,lambda:True))
            self.assertEqual(decision.call_count,3)  # Invalid file ref fails before consent.
        self.assertFalse(self.t.f.v.posts)

    async def test_receipt_survives_partial_recovery(self):
        await self.request('First request')
        g=self.t.s.goal
        plan=keyboard_args(dict(keys=['cmd+r','cmd+f'],text='',submit=False,app='Frontmost'))
        ticket=g.reserve(plan,self.t.s.view,g.turn)
        g.interrupted_result(ticket,plan)
        await self.request('Only refresh it')
        g.supersede(ticket,key('cmd+r'))
        self.assertTrue(g.repeated(key('cmd+f'),self.t.s.view))
        self.assertFalse(g.repeated(key('cmd+r'),self.t.s.view))

    async def test_cannot_retry_inflight_operation(self):
        await self.request('Close this')
        g=self.t.s.goal
        g.reserve(key('cmd+w'),self.t.s.view,g.turn)
        await self.request('One more')
        self.assertIsInstance(g.recover(key('cmd+w'),self.t.s.view,self.t.s.generation),str)

    async def test_field_identity_matters_even_if_empty(self):
        await self.request('Draft')
        g=self.t.s.goal
        action=step('type',text='note')
        ticket=g.reserve(action,self.t.s.view,g.turn)
        g.interrupted_result(ticket,action,'previous-field')
        await self.request('Try this')
        self.t.f.k.field['AXValue']=''
        v=self.t.s.view
        self.assertIsInstance(g.recover(action,v,v.generation,self.t.d),str)

    async def test_approval_cannot_move_to_another_button(self):
        await self.request('Check')
        self.t.s.live_reviews=True
        field=self.t.f.k.field
        field.update(AXRole='AXButton',AXTitle='Send')
        def swap(*args):
            field['AXTitle']='Pay'
            return True
        with patch.object(live_permissions,'request',side_effect=swap) as approval:
            self.assertFalse(live_permissions.permit(self.t.s,click(),lambda:True))
        approval.assert_called_once()

    async def test_shortcuts_cannot_bypass_consent(self):
        await self.request('Check')
        self.t.s.live_reviews=True
        with patch.object(live_permissions,'request',return_value=False) as approval:
            for chord in ('cmd+shift+d','shift+command+d','⌘↩','cmd+delete','return','numpadreturn'):
                self.assertFalse(live_permissions.permit(self.t.s,key(chord),lambda:True),chord)
        self.assertEqual(approval.call_count,6)

    async def test_trash_approval_shows_resolved_path(self):
        await self.request('Review')
        self.t.s.live_reviews=True
        from pathlib import Path
        item=Mock(path=Path('/mock/Contract.txt'))
        with patch.object(self.t.s.controls.files,'resolve',return_value=item), \
                patch.object(live_permissions,'request',return_value=False) as approval:
            self.assertFalse(live_permissions.permit(self.t.s,dict(kind='file_trash',source='F1'),lambda:True))
        self.assertIn('Contract.txt',approval.call_args.args[2])

    async def test_denied_keyboard_submit_does_not_reach_native(self):
        await self.request('Check')
        self.t.s.live_reviews=True
        with patch.object(live_permissions,'request',return_value=False) as approval:
            result=await self.t.f.run_plan(key('cmd+enter'))
        approval.assert_called_once()
        self.assertEqual(result['status'],'blocked')
        self.assertEqual(self.t.f.k.steps(),[])

    async def test_no_approval_for_ordinary_navigation(self):
        await self.request('Inspect')
        self.t.f.model_effect='routine'
        self.t.s.live_reviews=True
        with patch.object(live_permissions,'request',return_value=False) as approval:
            self.assertEqual((await self.t.f.run_plan(key('cmd+[')))['status'],'delivered')
        approval.assert_not_called()

    async def test_no_confirmation_authorizes_an_unresolved_target(self):
        await self.request('Look here')
        self.t.s.live_reviews=True
        self.t.s.declaration=dict(effect='send')
        self.t.d.ax.AXUIElementCopyElementAtPosition.return_value=(1,None)
        with patch.object(live_permissions,'request',return_value=True):
            self.assertFalse(live_permissions.permit(self.t.s,click(),lambda:True))
