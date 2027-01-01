"""Simulated desktop, speech, approvals and reversible moves. No real Mac input."""
import asyncio
import json
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch

import file_service as fs
import live_permissions as lp
import public_lookup as web
import review_check
import test_files
import test_public_lookup
import test_review_consent as rc
from test_action_sequence import click,key,step


class Actions(unittest.IsolatedAsyncioTestCase):
    setUp=rc.Consent.setUp
    asyncSetUp=rc.Consent.asyncSetUp
    request=rc.Consent.request
    prompt=rc.Consent.prompt
    tool=rc.Consent.tool

    async def test_quote_is_not_send_permission(self):
        bound=SimpleNamespace(name='Example',pid=100,wid=21,field='field',verified=True,
                              attempted=False,draft='message')
        for text in ("Don't send it yet",'Look at the calendar','Is this accurate?'):
            self.t.speech(text)
            words=self.s.research.topic.words
            self.s.declaration=dict(effect='send',authorization=words,commitment_target='Example',
                                    commitment_text='message')
            self.s.review_check=Mock(return_value='deny')
            with patch.object(self.s.controls.chat,'bound',bound),patch.object(lp,'request',return_value=False):
                self.assertFalse(lp.permit(self.s,step('chat_send','@1'),lambda:True))
            self.s.review_check.assert_called_once_with('send',dict(request=words,recipient='Example',draft='message'))

    async def test_reject_wrong_allow(self):
        text="No, don't do that"
        self.s.review_check=Mock(return_value='deny')
        await self.prompt(text)
        await self.tool(lp.ANSWER,dict(allow=True,reply=text))
        self.s.review_check.assert_called_once()
        self.assertFalse(self.t.f.v.posts)

    async def test_yes_cannot_approve_changed_payee_even_if_both_models_approve(self):
        self.enterContext(patch.object(lp,'payment_details',side_effect=[('Example','USD 20'),('Other','USD 20')]))
        self.field['AXTitle']='Pay now'
        self.s.review_check=Mock(return_value='allow')
        await self.prompt()
        await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
        self.s.review_check.assert_not_called()
        self.assertFalse(self.t.f.v.posts)
        for verb in ('pay','delete','commit','unknown'):
            self.assertTrue(lp.Target(verb,(),('AXButton','')).specific)

    async def test_cross_process_and_layer(self):
        d=self.s.driver
        for app,role in [('Dock','AXMenuItem'),('SystemUIServer','AXMenuItem'),
                         ('Editor','AXButton'),('SecurityAgent','AXButton')]:
            self.field.update(AXTitle='Empty Bin',AXRole=role)
            row=dict(kCGWindowOwnerPID=999,kCGWindowNumber=77,kCGWindowOwnerName=app,kCGWindowLayer=101)
            def allow(*args):
                target=self.s.review_action[1]
                self.assertEqual(target.anchor[:3],(999,app,77))
                self.assertTrue(target.specific)
                return True
            with patch('action_sequence.target',return_value=((999,(77,)),(10,10))), \
                 patch.object(d,'windows',return_value=[row]), \
                 patch.object(d.ax,'AXUIElementGetPid',return_value=(0,999)) as pid, \
                 patch.object(lp,'request',side_effect=allow) as review:
                self.assertTrue(lp.permit(self.s,click(),lambda:True))
                review.assert_called_once()
                pid.return_value=(0,100)
                self.assertFalse(lp.permit(self.s,click(),lambda:True))
                review.assert_called_once()

    async def test_missing_effect(self):
        self.field.update(AXTitle='Next')
        self.s.review_check=lambda *_:'routine'
        with patch.object(lp,'request',return_value=False) as prompt:
            await self.tool('mac_control',dict(actions=[click()]))
            prompt.assert_called_once()
        self.assertFalse(self.t.f.v.posts)

    async def test_control_check_and_failure(self):
        self.enterContext(patch.object(lp,'payment_details',return_value=('Example','USD 20')))
        for name,verdict in [('Place your order','pay'),('Betaal','pay'),('Stuur','send'),
                             ('Verwyder','delete'),('Bestellung aufgeben','pay'),('Confirm payment','pay'),
                             ('Move to Bin','delete'),('Remove filter','routine'),('Purchase orders','routine')]:
            self.field.update(AXTitle=name)
            self.s.review_check=Mock(return_value=verdict)
            with patch.object(lp,'request',return_value=False) as panel:
                self.assertEqual(lp.permit(self.s,click(),lambda:True),verdict=='routine',name)
                self.assertEqual(panel.call_count,int(verdict!='routine'))
                self.s.review_check.assert_called_once()
        self.s.review_check=Mock(side_effect=TimeoutError)
        with patch.object(lp,'request',return_value=False):
            self.assertFalse(lp.permit(self.s,click(),lambda:True))
            self.field.update(AXRole='AXRow',AXTitle='Please send this')
            self.assertTrue(lp.permit(self.s,click(),lambda:True))
            with patch.object(self.s.driver,'foreground',return_value=(100,'Terminal')):
                self.assertFalse(lp.permit(self.s,key('enter'),lambda:True))


class Files(unittest.TestCase):
    setUp=test_files.Files.setUp
    def init(self):
        self.source.live_reviews=True
        self.source.declaration=dict(effect='delete')
        self.driver.foreground.return_value=(101,'Finder')
        self.driver.front_window.return_value=(21,None)
        self.driver.windows.return_value=[dict(kCGWindowNumber=21,kCGWindowOwnerPID=101)]
        self.fs.folder_hint=self.down
        self.driver.ax.AXUIElementCopyAttributeValue.return_value=(1,None)
        self.second=self.down/'Beta.dmg'
        self.second.write_text('test')
        self.refs=[self.fs.record(fs.Item.capture(p))['ref'] for p in (self.doc,self.second)]
        self.args=fs.file_args(test_files.args('trash',','.join(self.refs)))

    def run_group(self):
        return self.source.controls.run(self.args,self.cancel,time.monotonic()+5)

    def finder(self):
        self.init()
        self.source.view=SimpleNamespace(generation=self.source.generation,keyboard=(101,(21,None)))
        data={'app':dict(AXFocusedWindow='win'),
              'win':dict(AXRole='AXWindow',AXChildren=['sidebar','list'],AXDocument=self.down.as_uri()),
              'sidebar':dict(AXIdentifier='Sidebar',AXSelectedRows=['other']),
              'list':dict(AXRole='AXOutline',AXSelectedRows=['one','two']),
              'one':dict(AXChildren=['first']),'first':dict(AXURL=self.doc.as_uri()),
              'two':dict(AXURL=self.second.as_uri())}
        self.driver.ax.AXUIElementCreateApplication.return_value='app'
        self.driver.ax.AXUIElementCopyAttributeValue.side_effect=lambda el,k,_:(0,data.get(el,{}).get(k))
        return data

    def test_finder_list_and_current_folder(self):
        self.finder()
        self.fs.folder_hint=None
        args=fs.file_args(test_files.args('list','Finder'))
        result=self.fs.run(args,self.cancel,time.monotonic()+3)
        self.assertEqual({r['ref'] for r in test_files.parse(result)['items']},set(self.refs))
        args=fs.file_args(test_files.args('find',name='Downloads',category='folder'))
        result=self.fs.run(args,self.cancel,time.monotonic()+3)
        self.assertEqual(test_files.parse(result)['items'][0]['path'],'~/Downloads')
        self.index.assert_not_called()

    def test_finder_shortcut_voice_resumes_manifest_only(self):
        self.finder()
        s=self.source
        s.input_turn=1
        captured=[]
        def review(*args):
            captured.append(s.review_action)
            return False
        with patch.object(lp,'request',side_effect=review),patch.object(fs,'native_trash',side_effect=lambda p:p.rename(self.home/p.name)) as move:
            s.controls.run(key('cmd+delete'),self.cancel,time.monotonic()+5)
            move.assert_not_called()
            self.assertEqual(len(captured),1)
            action,target,_=captured[0]
            self.assertEqual(action,self.args)
            self.assertFalse(target.specific)
            self.assertIn(str(self.doc),target.detail())
            self.assertIn(str(self.second),target.detail())
            s.input_turn+=1
            s.review_resume=captured[0]
            self.assertIn('Verified 2',self.run_group())
            self.assertEqual(move.call_count,2)
            self.driver.execute.assert_not_called()

    def test_partial_selection_never_falls_back_to_key(self):
        data=self.finder()
        data['two']={}
        with patch.object(lp,'request',return_value=True) as review,patch.object(fs,'native_trash') as move:
            self.source.controls.run(key('cmd+delete'),self.cancel,time.monotonic()+5)
            review.assert_not_called()
            move.assert_not_called()
            self.driver.execute.assert_not_called()

    def test_one_question_entire_task(self):
        self.init()
        with patch.object(lp,'request',return_value=True) as review, \
                patch.object(fs,'native_trash',side_effect=lambda p:p.rename(self.home/p.name)) as move:
            result=self.run_group()
            self.assertIn('Verified 2',result)
            review.assert_called_once()
            self.assertEqual(move.call_count,2)
            for p in (self.doc,self.second):self.assertIn(str(p),review.call_args.args[2])
            self.run_group()
            self.assertEqual(move.call_count,2)

    def test_partial_has_exact_receipt_and_no_second_prompt(self):
        self.init()
        def move(p):
            if p==self.second:raise fs.Issue('trash_failed')
            p.rename(self.home/p.name)
        with patch.object(lp,'request',return_value=True) as review,patch.object(fs,'native_trash',side_effect=move):
            result=self.run_group()
            self.assertTrue(result.startswith('File error trash_failed.'))
            self.assertIn(str(self.doc),result)
            self.assertTrue(self.second.exists())
            self.args['source']=self.refs[1]
            self.run_group()
            review.assert_called_once()

    def test_changed_item_cancels_entire_group(self):
        self.init()
        def approve(*args):
            self.second.write_text('substituted')
            return True
        with patch.object(lp,'request',side_effect=approve) as review,patch.object(fs,'native_trash') as move:
            self.run_group()
            review.assert_called_once()
            move.assert_not_called()

    def test_no_duplicate_or_parent_child(self):
        self.init()
        folder=self.fs.record(fs.Item.capture(self.down))['ref']
        with self.assertRaises(ValueError):fs.trash_refs(','.join(self.refs*2))
        with self.assertRaises(fs.Issue):self.fs.trash_items(folder+','+self.refs[0])

    def test_no_installed_app_substitution(self):
        self.init()
        app=self.home/'Beta.app'
        app.mkdir()
        self.index.return_value=([app,self.second],False)
        result=self.fs.run(fs.file_args(test_files.args('find',name='Beta')),self.cancel,time.monotonic()+4)
        self.assertIn('Beta.dmg',result)
        self.assertNotIn('Beta.app',result)
        self.args['source']=self.fs.record(fs.Item.capture(app))['ref']
        with patch.object(lp,'request',return_value=True) as panel,patch.object(fs,'native_trash') as move:
            self.run_group()
            panel.assert_not_called()
            move.assert_not_called()


class Search(unittest.IsolatedAsyncioTestCase):
    setUp=test_public_lookup.Integration.setUp
    connect=test_public_lookup.Integration.connect
    hear=test_public_lookup.Integration.hear

    async def test_late_output(self):
        self.s.live_reviews=True
        await self.connect()
        self.hear('Hey Sam, Pieter is leaving the company')
        self.c.message(json.dumps(dict(type='session.output_transcript.delta',delta='Last reply')))
        self.s.last_input-=5
        self.hear('What is the weather today?')
        self.assertFalse(self.s.research.topic.spoken('Pieter is leaving the company'))

    def test_queries(self):
        for q in ['best password managers','MH370 latest search news','Who wrote The Secret Garden?',
                  'AI token limits explained','what are bearer bonds','EK765 flight status today',
                  'basic requirements for a Schengen visa']:
            self.assertFalse(web.unsafe(q) or web.doubtful(q),q)
        for q in ['How far is 100000 miles in kilometres?','What is 250000 rand in dollars?',
                  '4111 1111 1111 1112']:
            self.assertFalse(web.unsafe(q),q)
            self.assertTrue(web.doubtful(q),q)
        for q in ['4111 1111 1111 1111','GB82 WEST 1234 5698 7654 32']:
            self.assertTrue(web.unsafe(q),q)

    def test_join(self):
        for prior,question,q in [('Look up the Boston Marathon','What day is it on?','next Boston Marathon date'),
            ('Look up the Boston Marathon','What day is it on?','What day is the Boston Marathon on?'),
            ('Tell me about the Space Needle','What time do they close tonight?',
             'What time does the Space Needle close tonight?')]:
            t=web.Topic()
            t.hear(1,prior,time.monotonic())
            t.handled_request(1)
            t.hear(2,question,time.monotonic())
            self.assertTrue(t.spoken(q),q)
            for extra in (' Paris',' 2028',' 7.15'):self.assertFalse(t.spoken(q+extra))
