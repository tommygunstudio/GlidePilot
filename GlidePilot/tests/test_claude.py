"""Real client-delegation path with fake APIs and a synthetic Mac."""
import asyncio
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch
import task_memory
import time

import action_models
import action_provider as provider
import claude_worker as worker
import diagnostics
from live_api import Call
from live_cost import Estimate, claude_price
from live_desktop import DesktopSource
import test_action_sequence as seq

KEY='sk-ant-'+'z'*32
USAGE=dict(input_tokens=100,output_tokens=9,cache_read_input_tokens=25,cache_creation_input_tokens=10)


def tool(name, args, identity='tool1'):
    return ('tool_use',dict(role='assistant',content=[
        dict(type='thinking',thinking='hidden',signature='preserved'),
        dict(type='tool_use',name=name,id=identity,input=args)]),USAGE)


def answer(text='Done'):
    return ('end_turn',dict(role='assistant',content=[dict(type='text',text=text)]),USAGE)


class Client(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.f=seq.Sequence()
        self.f.setUp()
        self.c,self.s=self.f.c,self.f.s
        self.addCleanup(self.s.close)
        self.s.action_model=action_models.AUTO
        self.s.claude_model=provider.SONNET
        self.s.claude_key=KEY
        self.s.use_quick=True
        self.offer=Mock(return_value='ok')
        self.enterContext(patch.object(worker,'SETTLE',0))
        self.enterContext(patch.object(worker,'client',return_value=AsyncMock()))
        self.api=self.enterContext(patch.object(worker,'complete',new_callable=AsyncMock))
        await self.c.negotiate(self.offer,'fake','sdp')
        self.hear('Please show me the Save button')

    def hear(self,text):
        self.c.message(json.dumps(dict(type='session.input_transcript.delta',delta=text)))

    def start(self,owner='d',target='client'):
        self.c.message(json.dumps(dict(type='session.delegation.created',delegation=dict(id=owner,target=target))))
        return self.c.claude.task

    def sent(self):
        return [json.loads(item.args[0]) for item in self.c.channel.send.call_args_list]

    async def test_conversational_end_and_mute(self):
        await self.guidance()
        for i,phrase in enumerate(('Okay, you can end and mute', 'You can stop sharing my screen',
                                   'Please go ahead and end sharing now', 'Okay you may end and mute please',
                                   'Yeah, end and mute', 'Thanks, end and mute', 'Alright, end the session',
                                   "I'm done, end and mute")):
            self.s.stop.clear()
            self.utterance(*list(phrase))
            self.assertFalse(self.s.stop.is_set())
            self.api.return_value=tool('end_sharing',{})
            await self.start(str(i))
            self.assertEqual(self.offered(),['end_sharing'])
            self.assertTrue(self.s.stop.is_set())
        for s in ("I don't think you can end and mute", "If you can end and mute",
                  "You can stop recording", "You can mute the video", "Tell me how you can end and mute"):
            self.assertFalse(worker.end_sharing(s))

    async def test_bad_tool_corrected_once_in_place(self):
        self.c.log=Mock()
        self.api.side_effect=[tool('web_search',{'secret':KEY}),
                              tool('mac_control',dict(actions=[seq.step('finish_task',text='Found it')]),'fixed')]
        await self.start()
        self.assertEqual(self.sent()[-1]['content'],'Found it')
        err=self.api.call_args.kwargs['messages'][-1]['content'][0]
        self.assertTrue(err['is_error'])
        self.assertIn('mac_control',err['content'])
        self.assertEqual(err['tool_use_id'],'tool1')
        events=[e for e in self.c.log.call_args_list if e.args[0]=='tool.unsupported']
        self.assertIn('web_search',str(events))
        self.assertNotIn(KEY,str(events))
        self.assertFalse(self.f.v.posts)

    async def test_invalid_input_is_distinct_and_private(self):
        self.api.return_value=tool('mac_control',[KEY])
        await self.start()
        self.assertIn('malformed',self.sent()[-1]['content'])
        self.assertNotIn(KEY,str(self.sent()))
        self.assertEqual(self.api.await_count,1)

    async def test_no_replay_after_input_and_bad_tool(self):
        self.api.side_effect=[tool('mac_control',dict(actions=[seq.click()])),
                              tool('web_search',{},'other')]
        await self.start()
        self.assertEqual(len(self.f.v.posts),3)
        self.assertEqual(self.api.await_count,2)
        self.assertIn('unsupported',self.sent()[-1]['content'])

    async def test_empty_promise_gets_one_followup(self):
        self.api.side_effect=[answer('I’ll check that now.'),answer("I'll try another way.")]
        await self.start()
        self.assertEqual(self.api.await_count,2)
        self.assertIn('No action',self.sent()[-1]['content'])
        self.assertFalse(self.f.v.posts)

    async def test_repeat_receives_one_terminal_hint(self):
        self.api.return_value=answer('Found it.')
        await self.start()
        for i in range(3):
            self.start(str(i))
            self.c.claude.expire_early(str(i))
        notes=[e for e in self.sent() if e['delegation_id']!='d']
        self.assertEqual(len(notes),1)
        self.assertEqual(notes[0]['type'],'session.thinking.append')
        self.assertIn('already handled',notes[0]['content'])
        self.assertEqual(self.api.await_count,1)

    async def test_delayed_words_after_active_signal(self):
        old=await self.active_request()
        self.start('early')
        self.hear('No, show the other file')
        await asyncio.gather(old,return_exceptions=True)
        self.api.side_effect=None
        self.api.return_value=answer('OK')
        self.assertIsNotNone(self.c.claude.task)
        await self.c.claude.task
        self.assertEqual(self.latest(),'No, show the other file')
        self.assertFalse(self.f.v.posts)

    async def test_pure_spacing_does_not_cancel_work(self):
        old=await self.active_request()
        try:
            self.hear(' ')
            self.assertFalse(old.cancelling())
        finally:
            old.cancel()
            await asyncio.gather(old,return_exceptions=True)

    async def test_last_step_requires_read_only_check(self):
        self.api.side_effect=[tool('mac_control',dict(actions=[seq.click()])),
                              tool('mac_control',dict(actions=[seq.click()]),'again')]
        with patch.object(worker,'STEPS',1):
            await self.start()
        self.assertEqual(self.api.await_count,2)
        self.assertEqual(self.offered(),[])
        self.assertEqual(len(self.f.v.posts),3)
        self.assertIn('limit',self.sent()[-1]['content'])

    async def test_cancel_before_stream_cleanup(self):
        self.api.side_effect=asyncio.CancelledError
        await asyncio.gather(self.start(),return_exceptions=True)
        self.assertFalse(self.c.estimate.pending)
        self.assertTrue(self.c.estimate.stats(12)['partial'])

    async def test_task_stop_does_not_claim_disconnect(self):
        self.api.return_value=tool('mac_control',dict(actions=[seq.step('stop_task')]))
        await self.start()
        self.assertFalse(self.s.stop.is_set())
        self.assertIn('sharing is still active',self.sent()[-1]['content'].lower())

    def test_url_must_be_last(self):
        import action_sequence
        plan=dict(actions=[seq.step('open_url',text='https://example.com'),seq.step('magnify')])
        self.assertIn('open_url',action_sequence.correction(plan))
        with self.assertRaises(ValueError):action_sequence.parse(plan)

    async def test_read_only_budget_summary_uses_fresh_image(self):
        self.api.side_effect=[tool('mac_control',dict(actions=[seq.click()])),answer('The menu is open.')]
        with patch.object(worker,'STEPS',1):
            await self.start()
        self.assertEqual(self.offered(),[])
        summary=self.api.call_args.kwargs['messages']
        self.assertEqual(len(summary),1)
        self.assertEqual(summary[0]['content'][-1]['type'],'image')
        self.assertIn('The menu is open.',self.sent()[-1]['content'])
        self.assertEqual(len(self.f.v.posts),3)

    async def test_real_journal_unsupported_tool_details_are_opt_in(self):
        for detailed in (False,True):
            with tempfile.TemporaryDirectory() as d:
                record=diagnostics.Journal('stream',directory=d,detailed=detailed,secret=KEY)
                self.c.log=record
                for name in ('web_search',KEY,'bad name\nsensitive'):
                    self.c.claude.tool_error(1,name,{'text':'unlogged'})
                rows=record.path.read_text()
                self.assertEqual('web_search' in rows,detailed)
                self.assertNotIn('sensitive',rows)
                self.assertNotIn(KEY,rows)
                self.assertNotIn('unlogged',rows)

    def released_command(self):
        from quick_voice import CommandSource
        self.s.one_shot = self.s.released = True
        self.s.early_owners = set()
        self.s.hold_event = CommandSource.hold_event.__get__(self.s)

    async def test_quick_view_only_starts_with_detail_and_overview(self):
        await self.guidance()
        self.released_command()
        self.s.point = dict(xy=[250,500])
        self.s.previous = []
        self.utterance('What does this do?')
        self.api.return_value = answer('Save.')
        await self.start()
        self.assertEqual(self.api.await_count,1)
        content = self.api.call_args.kwargs['messages'][0]['content']
        self.assertEqual(sum(p['type']=='image' for p in content),2)
        self.assertIn('Reference near (500,500)',str(content))
        self.assertIsNotNone(self.s.view.crop)
        self.assertEqual(self.offered(),['mac_guidance'])
        self.assertFalse(self.f.v.posts)

    async def test_quick_followup_after_pointer_moved(self):
        await self.guidance()
        self.released_command()
        self.s.point = dict(xy=[750,500])
        self.s.previous = [dict(reference=dict(xy=[250,500]))]
        self.utterance('Explain the one we just discussed')
        self.api.return_value = answer('Save.')
        await self.start()
        self.assertLess(self.s.view.crop[0],250)
        self.assertFalse(self.f.v.posts)

    async def test_quick_control_still_opens_on_full_desktop(self):
        self.released_command()
        self.s.point = dict(xy=[250,500])
        self.s.previous = []
        self.utterance('What does this do?')
        self.api.return_value = answer('Save.')
        await self.start()
        self.assertIsNone(self.s.view.crop)
        self.assertFalse(self.f.v.posts)

    async def test_one_guidance_call_for_numbered_tour(self):
        await self.guidance()
        self.utterance('Give me a numbered tour of both windows')
        seen = []
        def report(kind, request):
            if kind == 'annotation':
                seen.extend(m.label for m in (request.mark,*request.more))
                request.receipt.set_result('Verified 2-step walkthrough shown.')
        self.s.report = report
        self.api.side_effect = [tool('mac_guidance',dict(kind='show_walkthrough',x=250,y=500,
                                                        text='First | 750,500 Second')),answer('First then second.')]
        await self.start()
        self.assertEqual(seen,['First','Second'])
        self.assertEqual(self.api.await_count,2)
        self.assertEqual(self.offered(),['mac_guidance'])
        self.assertFalse(self.f.v.posts)

    async def test_view_only_cards_and_previews(self):
        await self.guidance()
        self.utterance('Show a card with a color palette')
        marks = []
        def report(kind, request):
            if kind == 'annotation':
                marks.append(request.mark.card.style)
                request.receipt.set_result('Verified annotation shown.')
        self.s.report = report
        self.api.side_effect = [tool('mac_guidance',dict(kind=k,text=t,x=x,y=y),str(i))
                                for i,(k,t,x,y) in enumerate([
                                    ('observe','',0,0),('show_card','Coast | Two colors',250,500),
                                    ('show_preview','palette | Ocean | #104050 | #55EEFF',750,500)])] + [answer('Shown')]
        await self.start()
        self.assertEqual(marks,['note','palette'])
        self.assertEqual(self.offered(),['mac_guidance'])
        self.assertFalse(self.f.v.posts)

    async def test_view_only_budget_review_has_no_action_tools(self):
        await self.guidance()
        self.hear('Describe the screen')
        self.api.side_effect=[tool('mac_guidance',dict(kind='observe',text='',x=0,y=0)),
                              answer('A window is visible.')]
        with patch.object(worker,'STEPS',1):
            await self.start()
        self.assertEqual(self.api.await_count,2)
        self.assertFalse(self.offered())
        self.assertIn('A window is visible.',self.sent()[-1]['content'])
        self.assertIsNone(self.c.claude.review_id)
        self.assertFalse(self.f.v.posts)

    async def test_payload_and_multistep(self):
        session=self.offer.call_args.args[1]
        self.assertEqual(session['delegation'],{'type':'client'})
        self.assertNotIn('triggers',session)
        self.assertIsNone(self.c.router)
        self.assertNotIn(KEY,str(session))
        self.assertIsNone(self.s.quick)
        history=[]
        async def reply(api,**params):
            history.append(copy.deepcopy(params))
            return tool('mac_control',dict(actions=[seq.step('magnify',x=250,y=500)])) if len(history)==1 else answer()
        self.api.side_effect=reply
        await self.start()
        self.assertEqual(len(history),2,self.sent())
        start,follow=history
        self.assertEqual(start['messages'],follow['messages'][:1])
        self.assertIn('input_schema',start['tools'][0])
        self.assertNotIn('parameters',start['tools'][0])
        self.assertEqual(start['messages'][0]['content'][-1]['source']['media_type'],'image/jpeg')
        self.assertEqual(follow['messages'][1]['content'][0]['signature'],'preserved')
        result=follow['messages'][-1]['content'][0]
        self.assertEqual(result['tool_use_id'],'tool1')
        self.assertEqual(result['content'][-1]['type'],'image')
        self.assertEqual([e['type'] for e in self.sent()],['session.thinking.append','session.commentary.append'])
        self.assertTrue(all(e['delegation_id']=='d' for e in self.sent()))
        self.assertEqual(self.sent()[-1]['content'],'Done')
        self.assertEqual(self.c.estimate.claude_units,2*claude_price(provider.SONNET,USAGE)[0])
        self.assertIsNone(self.c.error)

    async def test_finished_task_preserves_original_report(self):
        self.api.return_value=tool('mac_control',dict(actions=[seq.step('finish_task',text='Found Save')]))
        await self.start()
        self.assertEqual(self.sent()[-1]['content'],'Found Save')
        self.assertIsNone(self.start('next'))

    async def test_view_only_never_exposes_input(self):
        self.s.actions=False
        self.s.controls.run=Mock(side_effect=AssertionError)
        self.s.driver.workspace.frontmostApplication.return_value.processIdentifier.return_value=100
        await self.c.negotiate(self.offer,'fake','sdp')
        self.hear('Show me the button')
        self.api.return_value=tool('mac_control',dict(actions=[seq.click()]))
        await self.start()
        self.assertEqual([t['name'] for t in self.api.call_args.kwargs['tools']],['mac_guidance'])
        self.assertIn('unsupported',self.sent()[-1]['content'])
        self.s.controls.run.assert_not_called()

    async def test_cancel_late_stream_and_new_turn(self):
        began=asyncio.Event()
        async def late(*a,**kw):
            began.set()
            try:await asyncio.sleep(30)
            except asyncio.CancelledError:return tool('mac_control',dict(actions=[seq.click()]))
        self.api.side_effect=late
        task=self.start()
        await asyncio.wait_for(began.wait(),2)
        self.hear('Stop')
        await asyncio.gather(task,return_exceptions=True)
        self.assertFalse(self.f.v.posts)
        self.assertIsNone(self.start('late'))
        self.assertFalse(any('commentary' in e['type'] for e in self.sent()))
        self.api.side_effect=None
        self.api.return_value=answer()
        self.s.last_input=time.monotonic()-2
        self.hear('Show the other one')
        await self.start('second')
        self.assertEqual(self.sent()[-1]['delegation_id'],'second')
        self.assertEqual(len(self.api.call_args.kwargs['messages']),1)

    async def test_queued_tool_cancelled(self):
        self.api.return_value=tool('mac_control',dict(actions=[seq.click()]))
        async with self.s.action_lock:
            task=self.start()
            await asyncio.sleep(.03)
            self.hear('Cancel')
        await asyncio.gather(task,*list(self.c.work),return_exceptions=True)
        self.assertFalse(self.f.v.posts)
        self.api.assert_not_called()

    async def test_ignore_external_response_and_duplicate_delegations(self):
        self.api.return_value=answer()
        self.assertIsNone(self.start('other','responses'))
        task=self.start()
        self.start()
        await task
        self.start('duplicate')
        self.f.send(seq.click())
        await asyncio.sleep(.03)
        self.assertFalse(self.f.v.posts)
        self.assertEqual(self.api.await_count,1)

    async def test_malformed_end_and_refusal_do_not_dispatch(self):
        for i,reason in enumerate(('max_tokens','refusal','end_turn')):
            self.s.last_input=time.monotonic()-3
            self.hear('Click Save')
            _,response,usage=tool('mac_control',dict(actions=[seq.click()]))
            self.api.return_value=(reason,response,usage)
            await self.start(str(i))
            self.assertIn('Claude',self.sent()[-1]['content'])
        self.assertFalse(self.f.v.posts)

    async def test_concurrent_correction_retires_prior_stream(self):
        began=asyncio.Event()
        async def late(*a,**kw):
            if began.is_set():return answer('Latest request')
            began.set()
            try:await asyncio.sleep(30)
            except asyncio.CancelledError:return tool('mac_control',dict(actions=[seq.click()]))
        self.api.side_effect=late
        old=self.start()
        await asyncio.wait_for(began.wait(),2)
        self.hear('Actually just describe it')
        new=self.start('correction')
        self.assertIsNot(new,old)
        await asyncio.gather(old,new,return_exceptions=True)
        self.assertFalse(self.f.v.posts)
        self.assertEqual(self.sent()[-1]['content'],'Latest request')
        self.assertEqual(self.sent()[-1]['delegation_id'],'correction')
        self.assertFalse(self.c.claude.pending)

    async def test_cancel_before_settle(self):
        with patch.object(worker,'SETTLE',1):
            task=self.start()
            await asyncio.sleep(0)
            self.s.last_input=time.monotonic()-2
            self.hear('Another request')
            await asyncio.gather(task,return_exceptions=True)
        self.api.assert_not_called()
        self.assertEqual([e['type'] for e in self.sent()],['session.thinking.append'])
        self.assertIn('interrupted',self.sent()[0]['content'])

    async def test_stop_after_tool(self):
        async def stop(*a,**kw):
            if len(kw['messages'])==1:
                return tool('mac_control',dict(actions=[seq.step('magnify',x=250,y=500)]))
            self.s.stop.set()
            return tool('mac_control',dict(actions=[seq.click()]),'tool2')
        self.api.side_effect=stop
        await asyncio.gather(self.start(),return_exceptions=True)
        self.assertEqual(self.api.await_count,2)
        self.assertFalse(self.f.v.posts)
        self.assertFalse(any('commentary' in e['type'] for e in self.sent()))

    async def test_history_filtered_for_claude_only(self):
        with patch.object(task_memory,'load',return_value=[
            dict(when='2026-12-20 10:00',status='Blocked',note='Unrelated journal'),
            dict(when='2026-12-20 11:00',status='Blocked',note='Save button moved')]):
            self.s.memory=task_memory.History(Mock())
        await self.c.negotiate(self.offer,'fake','sdp')
        self.assertIn('Unrelated journal',self.offer.call_args.args[1]['instructions'])
        self.hear('Find Save')
        self.api.return_value=answer()
        await self.start()
        self.assertIn('Save button moved',str(self.api.call_args.kwargs['messages']))
        self.assertNotIn('Unrelated journal',str(self.api.call_args.kwargs))

    async def test_stop_prefix_requests(self):
        self.api.return_value=answer('Checking.')
        for i,phrase in enumerate(('Pause the video','Cancel my meeting','Wait, click the other one','Stop recording')):
            self.s.last_input=time.monotonic()-3
            self.hear(phrase)
            await self.start(str(i))
            self.assertIn(phrase,self.api.call_args.kwargs['messages'][0]['content'][0]['text'])
            self.assertNotIn('Possible stop or pause',str(self.api.call_args.kwargs['messages']))
        self.assertEqual(self.api.await_count,4)

    async def test_split_stop_sharing_requires_delegation_and_confirmation(self):
        self.hear('Stop')
        self.assertIsNone(self.start('disconnect'))
        self.assertFalse(self.s.stop.is_set())
        self.api.return_value=tool('end_sharing',{})
        self.hear(' sharing')
        await self.c.claude.task
        self.assertTrue(self.s.stop.is_set())
        self.assertFalse(self.f.v.posts)
        self.assertEqual(self.api.call_args.kwargs['messages'],[dict(role='user',content='Stop sharing')])

    async def test_stop_sharing_in_guidance_has_no_desktop_tools(self):
        self.s.actions=False
        await self.c.negotiate(self.offer,'fake','sdp')
        self.hear('Stop sharing')
        self.api.assert_not_called()
        self.assertFalse(self.s.stop.is_set())
        self.api.return_value=tool('end_sharing',{})
        await self.start()
        self.assertTrue(self.s.stop.is_set())
        self.assertEqual([t['name'] for t in self.api.call_args.kwargs['tools']],['end_sharing'])

    async def test_stop_is_not_a_new_task(self):
        for i,phrase in enumerate(('Stop','Please pause','Cancel that','Wait','Never mind','Do nothing','No more')):
            self.hear(phrase)
            self.assertIsNone(self.start(str(i)))
        self.api.assert_not_called()

    async def test_early_signal_after_finished_turn(self):
        self.api.return_value=tool('mac_control',dict(actions=[seq.step('finish_task',text='Save is visible')]))
        await self.start()
        self.api.return_value=answer('Next')
        self.assertIsNone(self.start('second'))
        self.assertEqual(self.api.await_count,1)
        self.hear('Now show Export')
        await self.c.claude.task
        self.assertEqual(self.sent()[-1]['delegation_id'],'second')
        self.assertIn('Now show Export',self.api.call_args.kwargs['messages'][0]['content'][0]['text'])
        self.assertEqual(self.api.await_count,2)

    async def test_expired_signal_never_claims_speech(self):
        self.api.return_value=answer()
        await self.start()
        with patch.object(worker,'LEAD',0):
            self.start('old')
        self.hear('Another request')
        self.assertIsNone(self.c.claude.task)
        self.assertEqual(self.api.await_count,1)

    async def test_late_words_stay_with_request(self):
        self.api.return_value=answer()
        with patch.object(worker,'SETTLE',1.05):
            task=self.start()
            await asyncio.sleep(.32)
            self.hear(' on the')
            await asyncio.sleep(1)
            self.hear(' left')
            await task
        self.assertEqual(self.api.await_count,1)
        self.assertIn('Save button on the left',self.api.call_args.kwargs['messages'][0]['content'][0]['text'])

    async def test_view_only_plans_early_but_holds_fast_results(self):
        await self.guidance()
        self.hear('Show me the Save button')
        began = asyncio.Event()
        async def fast(*args, **kw):
            began.set()
            return answer('Visible.')
        self.api.side_effect = fast
        with patch.object(worker, 'SETTLE', 1.05):
            task = self.start()
            await asyncio.wait_for(began.wait(), .9)
            self.assertFalse(task.done())
            self.assertFalse(any('commentary' in e['type'] for e in self.sent()))
            self.hear('stop')
            await asyncio.gather(task, return_exceptions=True)
        self.assertFalse(self.f.v.posts)
        self.assertFalse(any('commentary' in e['type'] for e in self.sent()))

    async def test_late_modifier_replaces_tentative_click_and_counts_both_calls(self):
        began = asyncio.Event()
        async def result(*args, **kw):
            if not began.is_set():
                began.set()
                return tool('mac_control',dict(actions=[seq.click()]))
            return answer('Found the one on the left.')
        self.api.side_effect = result
        with patch.object(worker,'SETTLE',1.05):
            first = self.start()
            await asyncio.wait_for(began.wait(), .95)
            self.assertFalse(self.f.v.posts)
            self.hear(' on the')
            self.hear(' left')
            second = self.c.claude.task
            self.assertIsNotNone(second)
            self.assertIsNot(first, second)
            await asyncio.gather(first, return_exceptions=True)
            await second
        self.assertEqual(self.latest(), 'Please show me the Save button on the left')
        self.assertEqual(self.api.await_count, 2)
        self.assertEqual(self.c.estimate.claude_units, 2*claude_price(provider.SONNET,USAGE)[0])
        self.assertFalse(self.f.v.posts)
        self.assertEqual(self.sent()[-1]['content'], 'Found the one on the left.')

    async def test_new_command_cannot_borrow_early_plan(self):
        with patch.object(worker,'SETTLE',1.05):
            old = await self.active_request()
            self.hear('Delete the file')
            await asyncio.gather(old, return_exceptions=True)
            self.assertIsNone(self.c.claude.task)
            self.assertEqual(self.api.await_count, 1)
            self.assertFalse(self.f.v.posts)

    async def early_plan(self, request, *late):
        """Deliver late words after the first model call, inside the quiet window."""
        began = asyncio.Event()
        async def reply(*args, **kw):
            began.set()
            return answer('Here it is.')
        self.api.side_effect = reply
        self.api.reset_mock()
        self.utterance(request)
        with patch.object(worker,'SETTLE',1.05):
            first = self.start(f'early-{time.monotonic()}')  # A repeated owner is ignored.
            await asyncio.wait_for(began.wait(), .95)
            for delta in late:
                self.hear(delta)
            last = self.c.claude.task
            await asyncio.gather(*(t for t in (first,last) if t), return_exceptions=True)
        return first

    async def test_thanks_during_early_plan_keeps_the_request(self):
        for late in ((' thanks',),(' thank',' you'),(' Thank you.',),(' please',' thanks')):
            with self.subTest(late=late):
                first = await self.early_plan('Show me the export button',*late)
                self.assertFalse(first.cancelled())
                self.assertEqual(self.api.await_count,1)
                self.assertEqual(self.latest(),'Show me the export button')
                self.assertEqual(self.sent()[-1]['content'],'Here it is.')
        self.api.side_effect = None
        self.api.return_value = answer()
        self.utterance('Now show Save')
        await self.start('after')
        self.assertEqual(self.latest(),'Now show Save')

    async def test_rest_of_sentence_replans_the_whole_phrase(self):
        for request,late in (('Circle the export',(' button',)),('Open',(' Safari',)),
                             ('Open the quarterly',(' report',' from',' Monday')),
                             ('Circle the export.',(' button',)),
                             ('Show me the button',(' thank',' goodness',' you exist'))):
            with self.subTest(request=request):
                first = await self.early_plan(request,*late)
                self.assertTrue(first.cancelled())
                self.assertEqual(self.api.await_count,2)
                self.assertEqual(self.latest(),request+''.join(late))
                self.assertEqual(self.sent()[-1]['content'],'Here it is.')
        self.assertFalse(self.f.v.posts)

    async def test_late_command_stop_or_correction_is_not_a_continuation(self):
        for late in (' Delete the file','. Delete it',' Thanks. Delete the file',' on the left. Delete it',' stop',', no, the other one',
                     ' scratch that',' thanks stop'):
            with self.subTest(late=late):
                first = await self.early_plan('Show me the Save button',late)
                self.assertTrue(first.cancelled())
                self.assertIsNone(self.c.claude.task)
                self.assertEqual(self.api.await_count,1)
        self.assertFalse(self.f.v.posts)

    async def test_lowercase_command_needs_new_delegation(self):
        for parts in ((' delete the file',), (' delete',' the file'), (' thanks',' delete the file'),
                      (' and then send it',), (' actually cancel that one',)):
            with self.subTest(parts=parts):
                await self.early_plan('Show me the Save button', *parts)
                self.assertIsNone(self.c.claude.task)
                self.assertEqual(self.api.await_count, 1)
                self.assertFalse(self.f.v.posts)

    async def test_control_name_is_still_a_continuation(self):
        self.assertFalse(worker.continues('Circle the', ' Delete the file'))
        for name in (' Save button', ' delete button'):
            self.assertTrue(worker.continues('Circle the', name))
            await self.early_plan('Circle the control named', name)
            self.assertEqual(self.latest(), 'Circle the control named'+name)
            self.assertFalse(self.f.v.posts)

    async def test_negative_words_mid_sentence_keep_the_prefix(self):
        self.api.return_value = answer()
        for i,words in enumerate((('Tell me why there is',' no',' sound'),('Show me the file I',' never',' finished'),
                                  ('Find the page that',' actually',' loads'))):
            with self.subTest(words=words), patch.object(worker,'SETTLE',.15):
                self.utterance(words[0])
                task = self.start(str(i))
                await asyncio.sleep(0)
                for word in words[1:]:
                    self.hear(word)
                await task
                self.assertEqual(self.latest(),''.join(words))

    async def test_split_correction_keeps_its_first_words(self):
        with patch.object(worker,'SETTLE',1.05):
            self.utterance('Click the current button')
            old = self.start()
            await asyncio.sleep(0)
            for word in (' actually',' the',' other',' one'):
                self.hear(word)
            await asyncio.gather(old,return_exceptions=True)
            self.assertTrue(old.cancelled())
            self.api.assert_not_called()
        self.assertEqual(self.c.claude.request,'actually the other one')

    async def test_redirect_during_quiet_even_without_live_reply(self):
        with patch.object(worker, 'SETTLE', 1.05):
            old = self.start()
            await asyncio.sleep(0)
            self.hear('Actually, the other button')
            await asyncio.gather(old, return_exceptions=True)
            self.assertTrue(old.cancelled())
            self.api.assert_not_called()
        self.api.return_value = answer()
        await self.start('correction')
        self.assertEqual(self.latest(), 'Actually, the other button')

    async def test_progress_rejection_is_local_to_message(self):
        self.api.return_value=answer()
        await self.start()
        for event in self.sent():
            self.c.message(json.dumps(dict(type='error',error=dict(code='invalid_value',
                           client_event_id=event['event_id']))))
        self.assertFalse(self.c.stop.is_set())
        self.assertTrue(self.c.steer_finish)
        self.assertFalse(self.c.claude.notices)
        self.c.message(json.dumps(dict(type='error',error=dict(code='other_error'))))
        self.assertTrue(self.c.stop.is_set())

    async def test_pending_completion_requires_recheck(self):
        async def response(*args,**kwargs):
            self.s.first_input=True
            self.c.message(json.dumps(dict(type='session.output_transcript.delta',
                                           delta='The deletion is still in progress.')))
            return tool('mac_control',dict(actions=[seq.step('finish_task',text='Deleted')]))
        self.api.side_effect=response
        await self.start()
        self.assertTrue(self.c.needs_check())
        self.assertIn('Pending result',self.sent()[-1]['content'])

    async def test_clarification_after_input(self):
        async def response(*a,**kw):
            self.s.first_input=True
            return answer('Which account?')
        self.api.side_effect=response
        await self.start()
        self.assertEqual(self.sent()[-1]['content'],'Which account?')

    async def test_cache_and_partial_usage(self):
        async def response(*a,**kw):
            self.assertEqual(kw['cache_control'],dict(type='ephemeral'))
            kw['on_partial'](USAGE)
            raise asyncio.CancelledError
        self.api.side_effect=response
        await asyncio.gather(self.start(),return_exceptions=True)
        self.assertEqual(self.c.estimate.claude_units,claude_price(provider.SONNET,USAGE)[0])
        self.assertTrue(self.c.estimate.stats(12)['partial'])
        self.assertFalse(self.c.estimate.pending)

    async def test_recording_stop_does_not_end_sharing(self):
        self.s.recording=Mock()
        self.s.recording.active.return_value=False
        self.hear('Stop')
        self.hear(' recording')
        self.api.side_effect=[tool('mac_control',dict(actions=[seq.step('stop_recording')])),answer()]
        await self.start()
        self.s.recording.stop_now.assert_called_once()
        self.assertFalse(self.s.stop.is_set())

    async def test_retry_limit_uses_plain_speech(self):
        bad=dict(actions=[seq.step('invalid',text='Private window',x=367,y=854)])
        self.api.side_effect=[tool('mac_control',bad,'first'),tool('mac_control',bad,'second')]
        await self.start()
        self.assertTrue(self.s.retry_exhausted)
        self.assertEqual(self.sent()[-1]['content'],'I could not verify the result. Please check the screen before continuing.')

    async def test_missing_transcript_prompts_recovery(self):
        await self.c.negotiate(self.offer,'fake','sdp')
        with patch.object(worker,'LEAD',0):
            await self.start()
        self.api.assert_not_called()
        self.assertIn('clarification',self.sent()[-1]['content'])

    def utterance(self, *deltas):
        # Leave the fixture's initial request behind without real-time sleeps.
        self.s.last_input=time.monotonic()-3
        for delta in deltas:
            self.hear(delta)

    def live_reply(self, text='Sure.'):
        self.c.message(json.dumps(dict(type='session.output_transcript.delta',delta=text)))

    def latest(self):
        first=self.api.call_args.kwargs['messages'][0]['content']
        self.assertIsInstance(first,list,'Unexpected disconnect request')
        return json.loads(first[0]['text'])['latest_request']

    def offered(self):
        return [t['name'] for t in self.api.call_args.kwargs.get('tools',[])]

    async def active_request(self, owner='d'):
        began=asyncio.Event()
        async def pending(*args,**kwargs):
            began.set()
            await asyncio.Future()
        self.api.side_effect=pending
        self.utterance('Open the budget file')
        task=self.start(owner)
        await asyncio.wait_for(began.wait(),2)
        return task

    async def test_complete_utterance_and_tools(self):
        examples=("Don't| cancel| the| meeting","Never| stop| the| backup",
                  "Do not| mute| the| speaker","Show me how to| cancel my order",
                  "Open Safari and| pause| the music","Please don't| mute")
        self.api.return_value=answer('Understood')
        for i,example in enumerate(examples):
            phrase=example.replace('|','')
            words=phrase.split()
            for j,deltas in enumerate(([phrase], [words[0],*(' '+w for w in words[1:])],
                                       example.split('|'), list(phrase))):
                with self.subTest(phrase=phrase,split=j):
                    count=self.api.await_count
                    self.utterance(*deltas)
                    self.assertEqual(self.api.await_count,count)
                    await self.start(f'phrase-{i}-{j}')
                    self.assertEqual(self.api.await_count,count+1)
                    self.assertEqual(self.offered(),['mac_control','mac_drag','mac_files','mac_keyboard'])
                    self.assertEqual(self.latest(),phrase)
                    control=self.api.call_args.kwargs['tools'][0]['input_schema']
                    self.assertNotIn('end_sharing',control['properties']['actions']['items']['properties']['kind']['enum'])
                    self.assertFalse(self.s.stop.is_set())

    async def test_stop_with_unclaimed_file_request(self):
        for i,stop in enumerate(('stop',' stop',' No, stop')):
            with self.subTest(stop=stop):
                self.utterance('Open the budget file',stop)
                self.assertIsNone(self.start(f'stop-{i}'))
                self.api.assert_not_called()
                self.assertFalse(self.f.v.posts)

    async def test_stop_followed_by_please_still_halts(self):
        self.utterance('Open the budget file',' stop',' please')
        self.assertIsNone(self.start())
        self.api.assert_not_called()

    async def test_correction_while_waiting_for_quiet(self):
        with patch.object(worker,'SETTLE',1):
            self.utterance('Open the budget file')
            task=self.start()
            await asyncio.sleep(0)
            self.live_reply()
            self.hear('no, the other file')
            self.assertTrue(task.cancelling())
            await asyncio.gather(task,return_exceptions=True)
        self.api.assert_not_called()
        self.api.return_value=answer()
        await self.start('correction')
        self.assertEqual(self.latest(),'no, the other file')

    async def test_negation_across_brief_pause(self):
        self.utterance("Please don't")
        self.s.last_input=time.monotonic()-1.4
        self.live_reply()
        self.hear(' mute')
        self.api.return_value=answer()
        await self.start()
        self.assertEqual(self.latest(),"Please don't mute")
        self.assertFalse(self.s.stop.is_set())

    async def test_early_delegation_waits_for_negated_verb(self):
        self.utterance("Please don't")
        self.api.return_value=answer()
        task=self.start()
        try:
            await asyncio.sleep(.08)
            self.api.assert_not_called()
            self.s.last_input=time.monotonic()-1.4
            self.live_reply()
            self.hear(' mute')
            await task
            self.assertEqual(self.latest(),"Please don't mute")
            self.assertFalse(self.s.stop.is_set())
        finally:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)

    async def test_unfinished_request_asks_before_acting(self):
        self.utterance("Please don't")
        self.s.last_input=time.monotonic()-3
        await self.start()
        self.api.assert_not_called()
        self.assertIn('?',self.sent()[-1]['content'])
        self.assertFalse(self.f.v.posts)

    async def test_correction_after_late_period(self):
        old=await self.active_request()
        self.live_reply()
        self.hear('.')
        await asyncio.gather(old,return_exceptions=True)
        self.hear('no, the other file')
        self.api.side_effect=None
        self.api.return_value=answer()
        await self.start('updated')
        self.assertEqual(self.latest(),'no, the other file')

    async def test_early_first_delegation_and_split_stop(self):
        await self.guidance()
        self.api.return_value=tool('end_sharing',{})
        task=self.start('early')
        self.hear('Stop')
        self.assertFalse(self.s.stop.is_set())
        self.hear(' screen sharing')
        await asyncio.gather(task,return_exceptions=True)
        self.assertTrue(self.s.stop.is_set())
        self.assertEqual(self.offered(),['end_sharing'])

    async def test_stop_while_settling(self):
        with patch.object(worker,'SETTLE',1):
            self.utterance('Open the budget file')
            old=self.start()
            await asyncio.sleep(0)
            self.hear(' stop')
            await asyncio.gather(old,return_exceptions=True)
            self.assertIsNone(self.start('again'))
            self.api.assert_not_called()

    async def test_stop_interrupts_active_work_immediately(self):
        for word in ('stop','pause','cancel','mute'):
            with self.subTest(word=word):
                old=await self.active_request('busy-'+word)
                self.hear(' '+word)
                self.assertTrue(self.s.cancel.is_set())
                self.assertTrue(old.cancelling())
                await asyncio.gather(old,return_exceptions=True)
                self.assertFalse(self.s.stop.is_set())
                self.assertFalse(self.f.v.posts)

    async def test_late_tail_after_live_speaks(self):
        for i,tail in enumerate((' please','.',' please.')):
            with self.subTest(tail=tail):
                old=await self.active_request(f'original-{i}')
                self.live_reply()
                self.hear(tail)
                await asyncio.gather(old,return_exceptions=True)
                self.api.side_effect=None
                self.api.return_value=answer()
                await self.start(f'updated-{i}')
                self.assertEqual(self.latest(),'Open the budget file'+tail)
                self.assertFalse(self.f.v.posts)

    async def test_late_tail_after_input_only_checks_screen(self):
        began=asyncio.Event()
        click=tool('mac_control',dict(actions=[seq.click()]))
        async def progress(*args,**kwargs):
            if len(kwargs['messages'])==1:return click
            began.set()
            await asyncio.Future()
        self.api.side_effect=progress
        self.utterance('Open the budget file')
        old=self.start()
        await asyncio.wait_for(began.wait(),2)
        self.assertEqual(len(self.f.v.posts),3)
        self.live_reply()
        self.hear(' please')
        await asyncio.gather(old,return_exceptions=True)
        self.api.side_effect=None
        self.api.return_value=click  # An attempted replay must be rejected locally.
        before=self.s.screen.get.call_count
        await self.start('late')
        self.assertEqual(len(self.f.v.posts),3)
        self.assertGreater(self.s.screen.get.call_count,before)
        self.assertEqual(self.latest(),'Open the budget file please')
        self.assertFalse(self.offered())
        self.assertIn('image',[p['type'] for p in self.api.call_args.kwargs['messages'][0]['content']])

    async def test_real_correction_and_next_request(self):
        old=await self.active_request()
        self.live_reply()
        self.hear('no, the other file')
        self.assertTrue(old.cancelling())
        await asyncio.gather(old,return_exceptions=True)
        self.api.side_effect=None
        self.api.return_value=tool('mac_control',dict(actions=[seq.step('finish_task',text='Found it')]))
        await self.start('correction')
        self.assertEqual(self.latest(),'no, the other file')
        self.hear('Show me the Save button')
        self.api.return_value=answer()
        await self.start('new')
        self.assertEqual(self.latest(),'Show me the Save button')
        self.assertFalse(self.f.v.posts)

    async def test_repeat_while_active_is_redundant(self):
        self.c.log=Mock()
        old=await self.active_request()
        try:
            self.start('repeat')
            self.c.claude.expire_early('repeat')
            self.assertTrue(any(call.args[0]=='delegation.redundant' for call in self.c.log.call_args_list))
            self.assertFalse(any(e['delegation_id']=='repeat' for e in self.sent()))
            self.assertFalse(old.cancelling())
            self.assertEqual(self.api.await_count,1)
        finally:
            old.cancel()
            await asyncio.gather(old,return_exceptions=True)

    async def test_finished_repeats_do_not_request_clarification(self):
        self.api.return_value=answer('Found it.')
        await self.start()
        for i in range(4):
            name=f'repeat-{i}'
            self.assertIsNone(self.start(name))
            self.c.claude.expire_early(name)
        self.assertEqual(self.api.await_count,1)
        for e in self.sent():
            if e['delegation_id']!='d':
                self.assertIn('already handled',e['content'].lower())
                self.assertNotIn('clarif',e['content'].lower())

    async def test_early_signal_needs_genuinely_new_words(self):
        self.api.return_value=answer('Found it.')
        await self.start()
        self.start('early')
        self.hear('.')
        await asyncio.sleep(0)
        self.assertIsNone(self.c.claude.task)
        self.assertEqual(self.api.await_count,1)
        self.hear('Show me the other window')
        await self.c.claude.task
        self.assertEqual(self.latest(),'Show me the other window')
        self.assertEqual(self.sent()[-1]['delegation_id'],'early')

    async def guidance(self):
        self.s.actions=False
        self.s.driver.workspace.frontmostApplication.return_value.processIdentifier.return_value=100
        await self.c.negotiate(self.offer,'fake','sdp')

    async def test_view_only_disconnect_phrases(self):
        await self.guidance()
        for i,phrase in enumerate(('Stop sharing my screen','Stop screen sharing')):
            with self.subTest(phrase=phrase):
                self.s.stop.clear()
                self.utterance(phrase)
                self.assertFalse(self.s.stop.is_set())
                self.api.return_value=answer('OK')
                await self.start(f'unconfirmed-{i}')
                self.assertFalse(self.s.stop.is_set())
                self.utterance(phrase)
                self.api.return_value=tool('end_sharing',{})
                await self.start(f'confirmed-{i}')
                self.assertEqual(self.offered(),['end_sharing'])
                self.assertEqual(self.api.call_args.kwargs['messages'],[dict(role='user',content=phrase)])
                self.assertTrue(self.s.stop.is_set())
                self.assertFalse(self.f.v.posts)

    async def test_unclear_disconnect_asks_without_tools(self):
        await self.guidance()
        for phrase in ('End the call','Disconnect'):
            with self.subTest(phrase=phrase):
                self.utterance(phrase)
                self.api.return_value=tool('end_sharing',{})
                await self.start(phrase)
                self.assertFalse(self.s.stop.is_set())
                self.assertEqual(self.sent()[-1]['type'],'session.commentary.append')
                self.assertIn('GlidePilot',self.sent()[-1]['content'])
                self.assertIn('?',self.sent()[-1]['content'])
                self.api.assert_not_called()

    async def test_view_only_recording_is_not_sharing(self):
        await self.guidance()
        for phrase in ('Stop recording','Stop screen recording',"Please don't mute"):
            with self.subTest(phrase=phrase):
                self.utterance(phrase)
                self.api.return_value=tool('end_sharing',{})
                await self.start(phrase)
                self.assertEqual(self.offered(),['mac_guidance'])
                self.assertEqual(self.latest(),phrase)
                self.assertFalse(self.s.stop.is_set())

    async def test_control_cannot_disconnect_via_mac_control(self):
        self.utterance('Stop screen recording')
        self.api.return_value=tool('mac_control',dict(actions=[seq.step('end_sharing')]))
        await asyncio.gather(self.start(),return_exceptions=True)
        self.assertFalse(self.s.stop.is_set())
        self.assertIn('Sharing is still active',self.sent()[-1]['content'])

    async def test_questions_preserve_internal_periods(self):
        for q in ('Should I email dana@example.com or sam@example.com?',
                  'Open budget.final.xlsx?', 'Use https://example.com/a.b?', 'Use 3.14?'):
            with self.subTest(q=q):
                self.utterance('Please check')
                async def respond(*args,**kwargs):
                    self.s.first_input=True
                    return answer('I tried. '+q)
                self.api.side_effect=respond
                await self.start(q)
                self.assertEqual(self.sent()[-1]['content'],q)

    def test_plain_stop_variants(self):
        for phrase in ('No, stop','Whoa, stop','Stop stop','Stop right there','Stop doing that','Oh wait'):
            with self.subTest(phrase=phrase):
                self.assertTrue(worker.interrupt_only(phrase))
        for phrase in ('Wait, click the other one','Stop recording','Pause the video'):
            with self.subTest(phrase=phrase):
                self.assertFalse(worker.interrupt_only(phrase))


    async def test_openai_unchanged(self):
        self.s.claude_model=None
        expected=self.s.session()
        c=Call(self.s,self.s.stop,Mock())
        await c.negotiate(self.offer,'fake','sdp')
        self.assertEqual(expected,self.offer.call_args.args[1])
        self.assertEqual(expected['delegation']['type'],'responses')
        self.assertIsNone(c.claude)

    async def test_invalid_key_never_falls_back(self):
        self.s.claude_key=''
        with self.assertRaisesRegex(Exception,'Anthropic'):
            await self.c.negotiate(self.offer,'fake','sdp')
        self.assertEqual(self.offer.call_count,1)


class Streaming(unittest.IsolatedAsyncioTestCase):
    async def test_stream_outlasts_usage_grace(self):
        api=Mock()
        api.messages.stream.return_value=AsyncMock()
        stream=api.messages.stream.return_value.__aenter__.return_value
        stream.current_message_snapshot.usage=Mock()
        stream.current_message_snapshot.usage.model_dump.return_value=USAGE
        began=asyncio.Event()
        async def delayed():
            began.set()
            await asyncio.Future()
        stream.get_final_message.side_effect=delayed
        final,partial=Mock(),Mock()
        with patch.object(worker,'USAGE_GRACE',.01):
            task=asyncio.create_task(worker.complete(api,on_final=final,on_partial=partial))
            await asyncio.wait_for(began.wait(),1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task,1)
        final.assert_not_called()
        partial.assert_called_once_with(USAGE)

    async def test_finished_stream_usage_after_cancel_never_dispatches(self):
        api=Mock()
        api.messages.stream.return_value=AsyncMock()
        stream=api.messages.stream.return_value.__aenter__.return_value
        began=asyncio.Event()
        async def delayed():
            began.set()
            await asyncio.sleep(.03)
            msg=Mock()
            msg.usage.model_dump.return_value=USAGE
            return msg
        stream.get_final_message.side_effect=delayed
        final,partial=Mock(),Mock()
        task=asyncio.create_task(worker.complete(api,on_final=final,on_partial=partial))
        await asyncio.wait_for(began.wait(),1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        final.assert_called_once_with(USAGE)
        partial.assert_not_called()

    async def test_sdk_cancel_captures_usage_so_far(self):
        api=Mock()
        api.messages.stream.return_value=AsyncMock()
        stream=api.messages.stream.return_value.__aenter__.return_value
        stream.get_final_message.side_effect=asyncio.CancelledError
        stream.current_message_snapshot.usage=Mock()
        stream.current_message_snapshot.usage.model_dump.return_value=USAGE
        partial=Mock()
        with self.assertRaises(asyncio.CancelledError):
            await worker.complete(api,on_partial=partial)
        partial.assert_called_once_with(USAGE)


class Settings(unittest.TestCase):
    def test_redaction(self):
        with tempfile.TemporaryDirectory() as folder:
            log=diagnostics.Journal('stream',directory=Path(folder),detailed=True,
                                    secret=('first-hidden-key','second-hidden-key'))
            log('backend.message',message='first-hidden-key plus second-hidden-key')
            log('cost.usage',provider='anthropic',target='haiku',input_tokens=10)
            log('log.end',state='finished')
            text=log.path.read_text()
            self.assertNotIn('hidden-key',text)
            self.assertIn('anthropic',text)
            self.assertIn('[redacted]',text)

    def test_preferences(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(provider,'FILE',Path(folder)/'provider'):
            self.assertEqual(provider.load(),(False,provider.SONNET))
            for on in (True,False):
                provider.save(on,provider.HAIKU)
                self.assertEqual(provider.load(),(on,provider.HAIKU))
            provider.FILE.write_text('bad')
            with self.assertRaises(ValueError):provider.load()

    def test_cost(self):
        usage=dict(USAGE,input_tokens=99965)
        self.assertEqual(claude_price(provider.HAIKU,usage)[0],99965*10+25+125+450)
        self.assertEqual(claude_price(provider.HAIKU,dict(usage,input_tokens=99966))[0],99966*50+125+625+2250)
        m=Estimate(Mock(),True)
        m.claude(provider.OPUS,dict(input_tokens=490000,output_tokens=0),'a',1)
        self.assertTrue(m.stats(60)['alert'])
        self.assertEqual(m.stats(60)['estimate'],'≈$2.03')
        self.assertEqual(m.stats(60)['claude'],1.96)
        self.assertEqual(m.stats(60)['openai'],.07)

    def test_errors_never_echo_secrets(self):
        for code,needle in [(401,'key'),(403,'denied'),(429,'rate'),(503,'unavailable'),(400,'credit')]:
            exc=RuntimeError(KEY)
            exc.status_code=code
            exc.body='credit balance is too low' if code==400 else KEY
            self.assertIn(needle,worker.error_text(exc))
            self.assertNotIn(KEY,worker.error_text(exc))
