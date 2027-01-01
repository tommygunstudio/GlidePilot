"""Exercise the Live handoff. All inputs, models, transactions and windows are simulated."""
import asyncio
import time
import threading
import unittest
from unittest.mock import Mock,patch

import live_permissions as lp
import test_review_consent as rc
import test_window_recording
from test_action_sequence import key,click,step


class VoiceActions(unittest.IsolatedAsyncioTestCase):
    setUp=rc.Consent.setUp
    asyncSetUp=rc.Consent.asyncSetUp
    request=rc.Consent.request
    tool=rc.Consent.tool
    prompt=rc.Consent.prompt

    async def ask(self,action,answer,**details):
        ready=asyncio.Event()
        loop=asyncio.get_running_loop()
        shown=[]
        def show(k,v):
            if k=='local_review':
                v.shown=time.monotonic()
                shown.append(v)
                loop.call_soon_threadsafe(ready.set)
        with patch.object(self.s,'report',side_effect=show):
            task=asyncio.create_task(self.tool('mac_control',dict(actions=[action],**details)))
            await asyncio.wait_for(ready.wait(),2)
            self.assertTrue(shown[0].voice)
            self.assertTrue(shown[0].specific)
            self.t.speech(answer)
            await task
        self.assertFalse(self.t.f.v.posts)
        self.assertFalse(self.t.f.k.steps())
        self.t.delegate()
        self.s.last_input-=1
        return shown[0]

    async def reply(self,words):
        await self.tool(lp.ANSWER,dict(allow=True,reply=words))

    async def test_finder_empty_bin_verified_one_use(self):
        words='Confirm empty the Bin.'
        self.s.driver.foreground.return_value=(100,'Finder')
        review=await self.ask(key('cmd+shift+delete'),words,effect='routine')
        self.assertIn('Permanently empty',review.question)
        await self.reply(words)
        self.assertEqual(self.t.f.k.steps(),['cmd+shift+delete'])
        await self.reply(words)
        self.assertEqual(len(self.t.f.k.steps()),1)

    async def test_short_yes_reprompts_without_click(self):
        self.s.driver.foreground.return_value=(100,'Finder')
        await self.ask(key('cmd+shift+delete'),'Yes.',effect='delete')
        deadline=self.s.pending_review.until
        await self.reply('Yes.')
        self.assertFalse(self.t.f.k.steps())
        self.assertTrue(self.s.pending_review.review.clarified)
        self.assertEqual(deadline,self.s.pending_review.until)
        words='Yes, empty the trash'
        self.t.speech(words)
        self.t.delegate()
        self.s.last_input-=1
        await self.reply(words)
        self.assertEqual(len(self.t.f.k.steps()),1)

    async def test_no_bare_yes_or_mixed_utterance(self):
        self.s.driver.foreground.return_value=(100,'Finder')
        self.s.review_check=Mock(return_value='allow')
        action=lp.target(self.s,key('cmd+shift+delete'))
        for speech in ['Yes','OK','Empty the bin','Confirm empty the Bin?',"Don't empty the bin",'I said empty the bin',
                       'Empty the bin but wait','Empty the bin, no','He said confirm empty my bin']:
            self.assertFalse(action.confirmed(self.s,speech),speech)

    def checkout(self):
        self.field.update(AXTitle='Pay now')
        values={'payee':'Example Store','total':'USD 25'}
        def read(el,k,out):
            if k=='AXFocusedWindow':return 0,'checkout'
            if el=='checkout' and k=='AXChildren':return 0,list(values)
            if el in values:
                return 0,dict(AXRole='AXStaticText',AXValue=values[el]).get(k)
            return self.t.f.k.read(el,k,out)
        self.s.driver.ax.AXUIElementCopyAttributeValue.side_effect=read
        self.s.review_check=Mock(return_value='USD 25')
        return values

    async def test_matching_spoken_payment_one_click(self):
        self.checkout()
        words='Pay 25 US dollars to Example Store'
        review=await self.ask(click(),words,effect='pay',commitment_target='Example Store',commitment_text='USD 25')
        self.assertIn('USD 25',review.question)
        self.assertIn('Example Store',review.question)
        await self.reply(words)
        self.assertEqual(len(self.t.f.v.posts),3)
        self.s.review_check.assert_called_once_with('payment',dict(recipient='Example Store',reply=words))

    async def test_changed_total_no_input(self):
        values=self.checkout()
        words='Pay 25 US dollars to Example Store'
        await self.ask(click(),words,effect='pay',commitment_target='Example Store',commitment_text='USD 25')
        values['total']='USD 250'
        await self.reply(words)
        self.assertFalse(self.t.f.v.posts)

    async def test_old_total_still_visible_as_subtotal(self):
        values=self.checkout()
        words='Pay 25 US dollars to Example Store'
        await self.ask(click(),words,effect='pay',commitment_target='Example Store',commitment_text='USD 25')
        values.update(subtotal='USD 25',total='USD 28')
        await self.reply(words)
        self.assertFalse(self.t.f.v.posts)

    async def test_wrong_amount_or_recipient(self):
        self.checkout()
        self.s.declaration=dict(effect='pay',commitment_target='Example Store',commitment_text='USD 25')
        target=lp.target(self.s,click())
        for words in ['Yes','Pay 25 US dollars to a different store','Pay 250 dollars to Example Store']:
            self.assertFalse(target.confirmed(self.s,words))
        self.s.review_check.assert_called_once()
        for answer in ['allow','USD 250','EUR 25','USD 25 or USD 250','unknown']:
            self.s.review_check.return_value=answer
            self.assertFalse(target.confirmed(self.s,'Pay twenty-five euros to Example Store'))
        self.s.review_check.return_value='deny'
        self.assertFalse(target.confirmed(self.s,'Do not pay USD 25 to Example Store'))

    async def test_spoken_price_with_decimal_and_currency(self):
        self.assertTrue(lp.same_payment('USD 25.00','USD 25','Pay twenty five US dollars'))
        self.assertTrue(lp.same_payment('€25','EUR 25.0','Pay 25 euros'))
        self.assertFalse(lp.same_payment('USD 25','$25','Pay 25 dollars'))
        self.assertFalse(lp.same_payment('USD 25','USD 25','Pay 250 US dollars'))
        self.assertFalse(lp.same_payment('USD 25','USD 25','Pay 25 or 20 dollars'))

    async def test_detail_uses_original_crop(self):
        from dataclasses import replace
        self.s.view=replace(self.s.view,crop=(150,400,200,200))
        self.checkout()
        words='Pay 25 US dollars to Example Store'
        await self.ask(dict(click(500),app='Detail'),words,effect='pay',
                       commitment_target='Example Store',commitment_text='USD 25')
        self.assertEqual(self.s.pending_review.action[0],click())
        await self.reply(words)
        self.assertEqual(len(self.t.f.v.posts),3)

    async def test_expired_during_fresh_view(self):
        from live_desktop import visual
        self.s.driver.foreground.return_value=(100,'Finder')
        words='Confirm empty the Bin'
        await self.ask(key('cmd+shift+delete'),words,effect='delete')
        pending=self.s.pending_review
        snapshot=visual.snapshot
        def expire(*args,**kwargs):
            pending.until=time.monotonic()-1
            return snapshot(*args,**kwargs)
        with patch.object(visual,'snapshot',side_effect=expire) as check:
            await self.reply(words)
            check.assert_called_once()
        self.assertFalse(self.t.f.k.steps())

    async def test_payment_without_local_evidence(self):
        self.field.update(AXTitle='Pay')
        self.s.declaration=dict(effect='pay',commitment_target='Other',commitment_text='USD 1')
        with patch.object(lp,'request',return_value=True) as grant:
            self.assertFalse(lp.permit(self.s,click(),lambda:True))
            grant.assert_not_called()

    async def test_approval_question_offered_to_live_once(self):
        from window_recording import Review
        c=self.t.c
        c.ready=True
        review=Review('live_action','test')
        review.question='Permanently empty the Bin?'
        review.voice=True
        review.shown=time.monotonic()
        self.s.pending_review=lp.Pending(review,1,review.shown+30,None)
        with patch.object(c,'send') as send:
            c.check_attention(review.shown+.01)
            c.check_attention(review.shown+.02)
        send.assert_called_once()
        self.assertIn(review.question,send.call_args.args[0]['content'])
        self.assertIn('aloud',send.call_args.args[0]['content'])

    async def test_expired_after_check(self):
        self.field['AXTitle']='Delete'
        await self.prompt('Delete the selected message')
        def check(*_):
            self.s.input_turn+=1
            return 'allow'
        self.s.review_check=check
        await self.reply('Delete the selected message')
        self.assertFalse(self.t.f.v.posts)

    async def test_draft_review_rebinds_exact_editor_and_text(self):
        w=object()
        action=step('chat_draft','@1','New text')
        saved=[]
        def wait(*_):
            saved.append(self.s.review_action)
            return False
        def verify(old):
            return lp.local_review(self.s,'draft',w,action,lambda:True,draft=('Alex','editor',old))
        with patch.object(lp,'request',side_effect=wait):
            self.assertFalse(verify('Original'))
            self.s.review_resume=saved[0]
            self.assertTrue(verify('Original'))
            self.assertFalse(verify('Newer'))
            action['text']='Other'
            self.assertFalse(verify('Original'))


class Draft(unittest.IsolatedAsyncioTestCase):
    async def test_replacement_is_exact_and_unsent(self):
        import test_chat_route
        t=test_chat_route.ChatTest()
        t.enterContext=self.enterContext
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)
        t.s.live_reviews=True
        t.s.approve=Mock(return_value=False)
        t.fixture.model_effect='routine'
        t.map['composer']['AXValue']='Earlier draft'
        await t.bind()
        saved=[]
        def capture(*_):
            saved.append(t.s.review_action)
            return False
        with patch.object(lp,'request',side_effect=capture):
            await t.run_plan(t.draft)
            t.ax.AXUIElementSetAttributeValue.assert_not_called()
            self.assertEqual(len(saved),1)
            await t.next_request()
            t.s.review_resume=saved[0]
            result=await asyncio.to_thread(t.s.controls.run,t.draft,threading.Event(),time.monotonic()+2)
            self.assertEqual(t.map['composer']['AXValue'],t.text,result)
            t.s.approve.assert_not_called()
            t.ax.AXUIElementPerformAction.assert_not_called()


class Recording(unittest.TestCase):
    setUp=test_window_recording.WindowRecording.setUp
    start=test_window_recording.WindowRecording.start
    record_display=test_window_recording.WindowRecording.record_display

    def test_voice_only_resumes_original_recording_target(self):
        self.s.live_reviews=True
        self.s.one_shot=False
        self.s.declaration=None
        self.s.review_resume=None
        saved=[]
        def capture(*_):
            saved.append(self.s.review_action)
            return False
        with patch.object(lp,'request',side_effect=capture),patch.object(self.r,'start_verified',return_value='started') as start:
            self.start()
            start.assert_not_called()
            self.s.review_resume=saved[0]
            self.record_display()
            start.assert_not_called()
            self.assertEqual(self.start(),'started')
            start.assert_called_once()
