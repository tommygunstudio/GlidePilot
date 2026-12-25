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
