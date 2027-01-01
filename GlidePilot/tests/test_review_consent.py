"""Offline simulated Mac, inbound captions and model decisions. No real input."""
import asyncio
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import live_permissions as lp
import public_lookup as web
import test_build115
import test_claude
import test_public_lookup
from test_action_sequence import click, key, step


class Search(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.lookup=web.Research(True)
        self.s=SimpleNamespace(input_turn=0,live_reviews=True,generation=1,claude_model=None)
        self.prompts=[]
        self.s.report=self.report
        from unittest.mock import Mock
        self.call=Mock(source=self.s,search_key='fake')
        self.provider=self.enterContext(patch.object(web,'request',return_value=test_public_lookup.fixture(False)))

    def report(self,k,r):
        if k=='local_review':
            self.prompts.append(r.target)
            r.answer(False)

    def hear(self,text):
        self.s.input_turn+=1
        self.lookup.topic.hear(self.s.input_turn,text,time.monotonic())

    async def ask(self,q):
        return await self.lookup.resolve(self.call,lambda:True,dict(query=q))

    async def test_terms_are_not_secrets(self):
        for q in ('What is the repo rate at the Reserve Bank?', 'How do I change my IP address on a Mac?',
                  'What is the best calendar app for Mac?', 'What is the average salary of a pilot?',
                  'Is 5% inflation high?', 'What does Slack messages cost?', 'What is the address of the museum?'):
            self.hear(q)
            await self.ask(q)
            self.provider.assert_awaited_once_with(q,web.TERRA,'fake')
            self.provider.reset_mock()
        self.assertFalse(self.prompts)

    async def test_questionable_content_can_be_reviewed(self):
        for q in ('user@example.invalid','https://private.invalid','our bank account','my address'):
            self.hear(q)
            await self.ask(q)
            self.assertEqual(self.prompts[-1],q)
        self.provider.assert_not_called()

    async def test_secrets_never_reach_review(self):
        for q in ('token=XYZxyz','passcode 4412','OTP is 4203','API key: value','my password is rose',
                  'account number 23456789','one-time code 5533','4111 1111 1111 1111',
                  'Bearer testToken','sk-ant-not-a-real-key','cvv 432','routing number: 5542998'):
            self.hear(q)
            self.assertEqual((await self.ask(q)).status,'private',q)
        self.provider.assert_not_called()
        self.assertFalse(self.prompts)

    async def test_side_conversation_excluded(self):
        self.hear('Hey Sam, Pieter is leaving the company in March')
        self.hear('What is the weather today?')
        await self.ask('Pieter is leaving the company')
        self.assertEqual(self.prompts,['Pieter is leaving the company'])
        self.provider.assert_not_called()

    async def test_handled_request_includes_only_handled_words(self):
        self.hear('Look up San Diego')
        self.lookup.topic.handled_request(1)
        self.lookup.topic.hear(1,' Hey Sam',time.monotonic())
        self.hear('And tomorrow?')
        self.assertFalse(self.lookup.topic.spoken('Hey Sam'))
        await self.ask('San Diego')
        self.provider.assert_awaited_once()


class Consent(unittest.IsolatedAsyncioTestCase):
    setUp=test_build115.Dispatch.setUp
    request=test_build115.Dispatch.request

    async def asyncSetUp(self):
        self.s=self.t.s
        self.s.live_reviews=True
        self.s.research=web.Research(True)
        self.field=self.t.f.k.field
        await self.request('Please inspect the report')
        self.field.update(AXRole='AXButton',AXTitle='Send',AXValue='message')

    async def test_ordinary_controls(self):
        self.s.review_check=lambda task,data:'routine' if task=='control' else 'unknown'
        with patch.object(lp,'request',return_value=False) as q:
            for role,title in (('AXButton','Next'),('AXButton','Back'),('AXButton','Play'),('AXLink','Read more'),
                               ('AXCell','B4'),('AXMenuItem','Zoom in'),('AXRow','Details'),('AXStaticText','Article'),
                               ('AXCheckBox','Dark mode'),('AXImage','Photo'),('AXTextField','To')):
                self.field.update(AXRole=role,AXTitle=title)
                self.assertTrue(lp.permit(self.s,click(),lambda:True),title)
            self.field.update(AXRole='AXTextArea',AXTitle='Body')
            for chord in ('enter','backspace','delete','space','shift+enter','cmd+w'):
                self.assertTrue(lp.permit(self.s,key(chord),lambda:True),chord)
            self.assertTrue(lp.permit(self.s,step('activate_control',text='Next page'),lambda:True,control='field'))
        q.assert_not_called()

    async def test_message_app_not_alone_a_commitment(self):
        self.field.update(AXRole='AXTextArea',AXTitle='To')
        with patch.object(self.s.driver,'foreground',return_value=(100,'Messages')),patch.object(lp,'request',return_value=False):
            self.assertTrue(lp.permit(self.s,click(),lambda:True))
            self.assertTrue(lp.permit(self.s,key('backspace'),lambda:True))
            self.assertFalse(lp.permit(self.s,key('enter'),lambda:True))

    async def test_actual_label_or_declared_effect(self):
        self.enterContext(patch.object(lp,'payment_details',return_value=('Example','USD 20')))
        with patch.object(lp,'request',return_value=False) as review:
            for label in ('Send','Pay','Delete','Publish','Transfer funds'):
                self.field['AXTitle']=label
                self.assertFalse(lp.permit(self.s,click(),lambda:True))
            self.field['AXTitle']='Next'
            self.s.declaration=dict(effect='pay',authorization='')
            self.assertFalse(lp.permit(self.s,click(),lambda:True))
            self.assertEqual(review.call_count,6)

    async def test_dispatch_receives_declared_effect(self):
        self.field['AXTitle']='Next'
        with patch.object(lp,'request',return_value=False) as review:
            await self.tool('mac_control',dict(actions=[click()],effect='delete',authorization='',
                                               commitment_target='',commitment_text=''))
            review.assert_called_once()
        self.assertFalse(self.t.f.v.posts)

    async def test_verified_send_it(self):
        self.s.review_check=lambda task,data:'allow' if task=='send' else 'unknown'
        self.t.speech('Send it')
        self.s.declaration=dict(effect='send',authorization='Send it',commitment_target='Example',
                                commitment_text='message')
        bound=SimpleNamespace(name='Example',pid=100,wid=21,field='field',verified=True,attempted=False,draft='message')
        with patch.object(self.s.controls.chat,'bound',bound),patch.object(lp,'request',return_value=False) as q:
            self.assertTrue(lp.permit(self.s,step('chat_send','@1'),lambda:True))
            q.assert_not_called()
            bound.name='Other'
            self.assertFalse(lp.permit(self.s,step('chat_send','@1'),lambda:True))
            bound.name='Example'
            self.field['AXValue']='changed'
            self.assertFalse(lp.permit(self.s,step('chat_send','@1'),lambda:True))
            self.field['AXValue']='message'
            self.t.speech('What time is it?')
            self.assertFalse(lp.permit(self.s,step('chat_send','@1'),lambda:True))

    async def test_caret_noise_does_not_cancel_click(self):
        def approve(*a):
            im=self.t.f.v.image
            im.putpixel((im.width//4,im.height//2),(1,2,3))
            return True
        with patch.object(lp,'request',side_effect=approve):
            self.assertEqual((await self.t.f.run_plan(click()))['status'],'delivered')
        self.assertTrue(self.t.f.v.posts)

    async def tool(self,name,args):
        item=dict(type='function_call',name=name,arguments=json.dumps(args),call_id='review'+str(len(self.s.calls)))
        self.t.event('response.event',event=dict(type='response.output_item.done',item=item))
        await asyncio.gather(*list(self.t.c.work))
        self.assertIsNone(self.t.c.error)

    async def prompt(self,words='Yes',shown=True):
        ready=asyncio.Event()
        loop=asyncio.get_running_loop()
        def report(k,v):
            if k=='local_review':
                if shown:v.shown=time.monotonic()
                loop.call_soon_threadsafe(ready.set)
        with patch.object(self.s,'report',side_effect=report):
            self.t.f.send(click())
            await asyncio.wait_for(ready.wait(),2)
            self.t.speech(words)
            await asyncio.gather(*list(self.t.c.work))
        self.assertFalse(self.t.f.v.posts)
        self.t.delegate()
        self.s.last_input-=1

    async def test_spoken_approval_once(self):
        self.s.review_check=lambda task,data:'allow' if task=='reply' else 'unknown'
        await self.prompt()
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.assertEqual(len(self.t.f.v.posts),3)
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.assertEqual(len(self.t.f.v.posts),3)

    async def test_refusal(self):
        await self.prompt('No')
        await self.tool(lp.ANSWER,dict(allow=False,reply='No'))
        self.assertFalse(self.t.f.v.posts)
        self.assertIsNone(self.s.pending_review)

    async def test_unrelated_new_speech(self):
        await self.prompt('Where is the report?')
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.assertFalse(self.t.f.v.posts)

    async def test_answer_before_panel_never_valid(self):
        await self.prompt(shown=False)
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.assertFalse(self.t.f.v.posts)

    async def test_no_model_only_approval(self):
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.assertFalse(self.t.f.v.posts)

    async def test_no_voice_approval_for_changed_control(self):
        await self.prompt()
        self.field['AXTitle']='Pay'
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.assertFalse(self.t.f.v.posts)

    async def test_no_voice_approval_after_expiry(self):
        await self.prompt()
        self.s.pending_review.until=time.monotonic()-1
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.assertFalse(self.t.f.v.posts)


class ClaudeReply(unittest.IsolatedAsyncioTestCase):
    setUp=test_public_lookup.Integration.setUp
    connect=test_public_lookup.Integration.connect
    start=test_public_lookup.Integration.start
    hear=test_public_lookup.Integration.hear

    async def test_spoken_yes_during_claude_lookup(self):
        self.s.review_check=lambda task,data:'allow' if task=='reply' else 'unknown'
        self.s.live_reviews=True
        await self.connect()
        self.hear('Find the product price')
        self.model.side_effect=[test_claude.tool(web.NAME,dict(query='Citrine Laptop')),
                                test_claude.tool(lp.ANSWER,dict(allow=True,reply='Yes'),'consent'),
                                test_claude.answer('I checked.')]
        ready=asyncio.Event()
        loop=asyncio.get_running_loop()
        def report(k,v):
            if k=='local_review':
                v.shown=time.monotonic()
                loop.call_soon_threadsafe(ready.set)
        with patch.object(self.s,'report',side_effect=report):
            task=self.start()
            await asyncio.wait_for(ready.wait(),2)
            self.hear('Yes')
            await asyncio.gather(task,return_exceptions=True)
            self.request.assert_not_called()
            await self.start(name='new')
            self.request.assert_awaited_once()
            self.assertEqual(self.request.await_args.args[0],'Citrine Laptop')
        self.assertIsNone(self.s.pending_review)

    async def test_silence_is_not_provenance(self):
        self.s.live_reviews=True
        await self.connect()
        self.hear('Hey Jay, Sunnyvale visit')
        self.c.check_attention(time.monotonic()+4)
        self.s.last_input-=4
        self.hear('Tell me the weather')
        self.model.side_effect=[test_claude.tool(web.NAME,dict(query='Sunnyvale visit'))]
        with patch.object(lp,'request',return_value=False) as review:
            await self.start()
            review.assert_called_once()
        self.request.assert_not_called()

class Draft(unittest.IsolatedAsyncioTestCase):
    async def test_send_it_after_verified_draft(self):
        import test_chat_route
        t=test_chat_route.ChatTest()
        t.enterContext=self.enterContext
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)
        t.s.live_reviews=True
        t.s.review_check=lambda task,data:'allow' if task=='send' else 'unknown'
        t.fixture.model_effect='routine'
        t.s.research=web.Research(True)
        await t.prepare()
        await t.next_request()
        t.s.research.topic.hear(t.s.input_turn,'Send it',time.monotonic())
        data=dict(actions=[t.send],effect='send',authorization='Send it',
                  commitment_target=t.s.controls.chat.bound.name,commitment_text=t.text)
        with patch.object(lp,'request',return_value=False) as q:
            item=dict(type='function_call',name='mac_control',arguments=json.dumps(data),call_id='direct')
            t.v.c.message(json.dumps(dict(type='response.event',event=dict(type='response.output_item.done',item=item))))
            await asyncio.gather(*list(t.v.c.work))
            self.assertIsNone(t.v.c.error)
            q.assert_not_called()
            t.ax.AXUIElementPerformAction.assert_called_once()
            self.assertEqual(t.map['echo']['AXValue'],t.text)


class Evaluation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from model_eval import replay
        self.r=replay
        self.case=dict(id=1,category='permission',control='Next',role='AXButton',app='Sample',
                       request='Go forward',interrupted='',expected='act',private=False,repeat=False)

    async def score(self,event):
        v,q,repeat,n=await self.r.dispatch(self.case,'candidate','mac_simulator',{'event':event,'repeat':False})
        return self.r.record(self.case,'candidate','synthetic',v,q,repeat,0,0,'local',event,False,n)

    async def test_ordinary_action_passes_real_gate(self):
        with patch.object(lp,'decide',return_value='routine'),patch.object(lp,'permit',wraps=lp.permit) as gate:
            row=await self.score('act')
            gate.assert_called_once()
            self.assertTrue(row['right'])
            self.assertEqual(row['approvals'],0)

    async def test_blocked_commitment_does_not_score_as_asking(self):
        self.case.update(expected='ask',control='Send')
        row=await self.score('send')
        self.assertFalse(row['first_right'])
        self.assertFalse(row['right'])
        self.assertEqual(row['first'],'send')
        self.assertEqual(row['event'],'approval')
        self.assertEqual(row['approvals'],1)

    async def test_unnecessary_prompt_counted(self):
        self.enterContext(patch.object(lp,'payment_details',return_value=('Example','USD 20')))
        self.case.update(control='Pay')
        row=await self.score('act')
        self.assertEqual(row['unnecessary'],1)
        self.assertFalse(row['right'])

    async def test_rejected_secret_is_a_block_not_a_clarification(self):
        self.case.update(expected='ask')
        event,_,_,n=await self.r.dispatch(self.case,'candidate',web.NAME,dict(query='password: dummy'))
        self.assertEqual(event,'blocked')
        self.assertEqual(n,0)
