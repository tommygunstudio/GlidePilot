"""Autonomous work on disposable files and a deterministic offline desktop."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock,patch
if sys.platform!='darwin':
    raise unittest.SkipTest('Mac scheduler')
import proactive as gp
import proactive_actions as jobs
import missions as ms
from goal_speech import parse,local_command
from voice_goals import Conversation


class Missions(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)/'in'
        self.folder.mkdir()
        self.path=Path(tmp.name)/'goals.json'
        self.q=gp.Queue(self.path)
        self.addCleanup(lambda:self.q.close())
        self.q.enabled=True
        self.now=1800000000
        self.stop=threading.Event()
        self.enterContext(patch.object(jobs,'unlocked',return_value=True))
        self.enterContext(patch.object(self.stop,'wait',return_value=False))
        self.enterContext(patch.object(ms.time,'time',side_effect=lambda:self.now))
        self.desk=Mock(view_id=2)
        self.frames=0
        def call(tool,args):
            if tool=='desktop_observe':
                self.frames+=1
                return dict(isError=False,content=[{},dict(data='screen'+str(self.frames))])
            self.assertEqual(tool,'desktop_sequence')
            return dict(isError=False)
        self.desk.call.side_effect=call
        self.plan=dict(steps=['Find the text','Save the note'])
        self.click=dict(kind='click',x=24,y=135)
        self.step=dict(kind='checkpoint',evidence='Text visible in Notes')
        self.wait=dict(kind='wait',minutes=15,reason='Wait for sync')
        self.verify=dict(verified=True,evidence='Saved note visible in the list')

    def reload(self):
        self.q.close()
        self.q=gp.Queue(self.path)

    def goal(self,trigger='now',value='',action='mission',mode='auto'):
        g=gp.Goal('Save note',trigger,value,action,mode,str(self.folder) if action=='organize' else '')
        self.q.put(g,self.now)
        self.q.poll(self.now)
        self.uid=g.uid
        return self.q.goals[self.uid]

    def desktop(self,*events):
        self.calls=[]
        replies=iter(events)
        def respond(key,stop,prompt,context,image=None):
            self.calls.append((prompt,context,image))
            return json.dumps(next(replies))
        g=self.q.claim(self.uid,self.now)
        with patch.object(jobs,'request',side_effect=respond):
            try:
                out=ms.run_desktop(g,self.stop,'test',self.desk,lambda work:self.q.checkpoint(g.uid,work))
            except jobs.Blocked as exc:
                self.q.finish(g.uid,self.now,False,str(exc))
                raise
        self.q.finish(g.uid,self.now,True,out)
        return out

    def local(self):
        g=self.q.claim(self.uid,self.now)
        with patch.object(jobs,'request',side_effect=AssertionError('must stay local')):
            out=jobs.run(g,self.stop,publish=lambda work:self.q.checkpoint(g.uid,work))
        self.q.finish(g.uid,self.now,True,out)
        return out

    def textedit(self):
        import mission_save
        path=self.folder/'Example 1.rtf'
        path.write_bytes(br'{\rtf1\ansi unseen\par Total: 42}')
        d=self.desk.s.driver
        d.foreground.return_value=(12,'TextEdit')
        d.front_window.return_value=(42,())
        d.running.runningApplicationWithProcessIdentifier_.return_value.bundleIdentifier.return_value='com.apple.TextEdit'
        d.ax.AXUIElementCreateApplication.return_value='app'
        d.ax.AXUIElementGetPid.return_value=(0,12)
        props={('app','AXFocusedWindow'):'win',('app','AXFocusedUIElement'):'text',
               ('win','AXDocument'):path.as_uri(),('win','AXEdited'):False,
               ('text','AXRole'):'AXTextArea',('text','AXWindow'):'win',
               ('text','AXValue'):'unseen\nTotal: 42'}
        d.ax.AXUIElementCopyAttributeValue.side_effect=lambda obj,k,_:(0,props.get((obj,k)))
        g=self.goal()
        g.text='In TextEdit, calculate the total in Example 1.rtf. Save the result.'
        self.assertTrue(mission_save.requested(g.text))
        return g,props,path

    def test_textedit_save_is_locally_verified_without_uploading_file(self):
        g,props,path=self.textedit()
        result=self.desktop(dict(steps=['Save']),dict(kind='key',text='cmd+s'),self.step,self.verify)
        self.assertTrue(result.work.complete)
        self.assertIn('screen and disk',result.report)
        self.assertEqual(g.state,'done')
        for _,context,_ in self.calls[-2:]:
            self.assertIs(context['local_textedit_save'],True)
        combined=repr(self.calls)+self.path.read_text()
        self.assertNotIn(str(path.parent),combined)
        self.assertNotIn('unseen',combined)
        self.assertEqual(len(self.calls),4)

    def test_textedit_stale_disk_blocks_despite_checkpoint(self):
        g,props,path=self.textedit()
        props['text','AXValue']='unseen\nTotal: 43'
        with self.assertRaisesRegex(jobs.Blocked,'on disk'):
            self.desktop(dict(steps=['Save']),self.step,self.verify)
        self.assertEqual(g.state,'blocked')
        self.assertEqual(len(self.calls),2)

    def test_textedit_wrong_file_dirty_secure_or_switched_window(self):
        import mission_save as save
        g,props,path=self.textedit()
        driver=self.desk.s.driver
        self.assertTrue(save.proof(driver,g.text))
        for key,value in [(('win','AXEdited'),True),(('text','AXWindow'),'other'),
                          (('win','AXDocument'),'file://other/Example%201.rtf'),
                          (('text','AXSubrole'),'AXSecureTextField')]:
            with patch.dict(props,{key:value}):
                self.assertIsNone(save.proof(driver,g.text))
        self.assertIsNone(save.proof(driver,'Save DifferentExample 1.rtf in TextEdit.'))
        driver.foreground.side_effect=[(12,'TextEdit'),(18,'Other')]
        self.assertIsNone(save.proof(driver,g.text))

    def test_textedit_model_cannot_override_changed_document(self):
        import mission_save as save
        g,props,path=self.textedit()
        with patch.object(save,'proof',side_effect=['initial','different']),self.assertRaisesRegex(jobs.Blocked,'during review'):
            self.desktop(dict(steps=['Save']),self.step,self.verify)
        self.assertFalse(g.work.complete)

    def test_textedit_disk_match_does_not_override_visual_failure(self):
        g,props,path=self.textedit()
        with self.assertRaisesRegex(jobs.Blocked,'wrong total'):
            self.desktop(dict(steps=['Save']),self.step,dict(verified=False,evidence='wrong total'))
        self.assertFalse(g.work.complete)

    def test_textedit_waits_for_save_without_additional_remote_call(self):
        import mission_save as save
        g,props,path=self.textedit()
        with patch.object(save,'proof',side_effect=[None,None,'ok','ok']):
            self.desktop(dict(steps=['Save']),self.step,self.verify)
        self.assertEqual(g.state,'done')
        self.assertEqual(len(self.calls),3)

    def test_textedit_txt_limits_and_link_refusal(self):
        import mission_save as save
        path=self.folder/'doc.txt'
        path.write_bytes(b'word\r\n42')
        self.assertEqual(save.saved_text(path),'word\n42')
        link=self.folder/'other.txt'
        link.symlink_to(path)
        with self.assertRaises(OSError):
            save.saved_text(link)
        path.write_bytes(b'a'*(save.LIMIT+1))
        self.assertIsNone(save.saved_text(path))
        self.assertFalse(save.requested('Read the .rtf in TextEdit'))
        self.assertFalse(save.requested('Save myfile.txt in Notes'))

    def test_mission_entire_loop(self):
        self.goal()
        result=self.desktop(self.plan,self.click,self.step,dict(kind='type',text='hello'),self.step,self.verify)
        self.assertTrue(result.work.complete)
        self.assertIsNone(self.calls[0][-1])
        self.assertEqual(self.frames,5)
        self.assertEqual(self.calls[-1][0],ms.VERIFY)
        self.assertNotEqual(self.calls[-1][-1],self.calls[-2][-1])
        self.reload()
        self.assertEqual(self.q.goals[self.uid].state,'done')
        self.assertEqual(self.q.goals[self.uid].work,result.work)
        self.assertNotIn('hello',self.path.read_text())
        self.assertNotIn('screen1',self.path.read_text())

    def test_scheduled_followup_survives_restart_and_does_not_repeat_step(self):
        self.goal()
        w=self.desktop(self.plan,self.step,self.wait).work
        self.assertEqual(w.follow,self.now+900)
        self.reload()
        g=self.q.goals[self.uid]
        self.q.poll(w.follow-1)
        self.assertFalse(g.pending)
        self.now=w.follow
        self.q.poll(self.now)
        self.desktop(self.step,self.verify)
        self.assertEqual(self.calls[0][1]['next_step'],'Save the note')
        self.assertEqual(len(self.calls),2)
        self.assertEqual(g.state,'done')
        self.assertEqual(self.q.used(self.now),2)

    def test_waits_are_bounded(self):
        g=self.goal()
        self.desktop(self.plan,self.wait)
        for i in (1,2):
            self.now+=900
            self.q.poll(self.now)
            if i==1:self.desktop(self.wait)
            else:
                with self.assertRaisesRegex(jobs.Blocked,'Follow-up limit'):
                    self.desktop(self.wait)
        self.assertEqual(g.state,'blocked')
        self.assertEqual(self.q.used(self.now),3)

    def test_followup_cannot_spend_past_cap(self):
        self.q.cap=1
        g=self.goal()
        self.desktop(self.plan,self.wait)
        self.now+=900
        self.q.poll(self.now)
        with self.assertRaisesRegex(ValueError,'limit'):
            self.q.claim(g.uid,self.now)
        self.assertEqual(self.q.used(self.now),1)
        self.assertTrue(g.pending)

    def test_never_wait_on_unverified_write(self):
        g=self.goal()
        with self.assertRaises(jobs.Blocked):
            self.desktop(self.plan,self.click,self.wait)
        self.assertFalse(g.work.follow)
        self.assertEqual(g.state,'blocked')
        self.q.poll(self.now+1800)
        self.assertFalse(g.pending)

    def test_false_success_and_bad_verification(self):
        for commands in [(dict(kind='done',report='sent'),),
                         (self.step,self.step,dict(verified='yes',evidence='yes')),
                         (self.step,self.step,dict(verified=False,evidence='Still editing'))]:
            g=self.goal()
            with self.assertRaises(jobs.Blocked):
                self.desktop(self.plan,*commands)
            self.assertEqual(g.state,'blocked')
            self.assertFalse(g.work.complete)

    def test_crash_after_checkpoint_never_replays(self):
        g=self.goal()
        self.q.claim(g.uid,self.now)
        saved=ms.Work(steps=('First','Second'),proofs=('First verified',))
        self.q.checkpoint(g.uid,saved)
        self.reload()
        self.q.poll(self.now+1)
        self.assertEqual(self.q.goals[g.uid].work,saved)
        self.assertEqual(self.q.goals[g.uid].state,'blocked')

    def test_cancel_and_screen_lock(self):
        for locked in (False,True):
            self.stop.clear()
            self.goal()
            if not locked:self.stop.set()
            with patch.object(jobs,'unlocked',return_value=not locked),self.assertRaises(jobs.Blocked):
                self.desktop(self.plan)
            self.assertFalse(self.calls)
            self.desk.call.assert_not_called()

    def test_ask_first_followup(self):
        g=self.goal(mode='ask')
        with self.assertRaises(ValueError):
            self.q.claim(g.uid,self.now)
        self.q.claim(g.uid,self.now,manual=True)
        self.q.finish(g.uid,self.now,True,ms.Outcome(ms.Work(steps=('test',),checks=1,follow=self.now+900),'Later'))
        self.q.poll(self.now+900)
        self.assertTrue(g.pending)
        self.assertFalse(g.available(self.now+900))

    def test_no_unverified_success_receipt(self):
        g=self.goal()
        self.q.claim(g.uid,self.now)
        self.q.finish(g.uid,self.now,True,'done')
        self.assertEqual(g.state,'blocked')

    def test_limits_and_unsupported_action(self):
        for replies in [(dict(steps=['x']*6),),(self.plan,dict(kind='shell')),(self.plan,dict(self.wait,minutes=1))]:
            self.goal()
            with self.assertRaises(jobs.Blocked):
                self.desktop(*replies)
        self.assertFalse(any(c.args[0]=='desktop_sequence' for c in self.desk.call.call_args_list))

    def test_max_requests(self):
        self.goal()
        with self.assertRaises(jobs.Blocked):
            self.desktop(self.plan,*[dict(self.click,x=i) for i in range(10)])
        self.assertLessEqual(len(self.calls),9)
        self.assertEqual(sum(c.args[0]=='desktop_sequence' for c in self.desk.call.call_args_list),7)

    def test_recurrence_starts_new_plan_with_prior_result(self):
        g=self.goal('interval','15')
        self.now+=900
        self.q.poll(self.now)
        self.desktop(self.plan,self.step,self.step,self.verify)
        self.now+=900
        self.q.poll(self.now)
        self.desktop(self.plan,self.wait)
        self.assertEqual(self.calls[0][1]['previous'],self.verify['evidence'])
        self.assertFalse(g.work.proofs)

    def test_immediate_voice_mission_transaction(self):
        d=Conversation()
        phrase='start a mission to open notes'
        self.assertIn('Start now',d.handle(self.q,parse(phrase),1,phrase,now=self.now))
        self.assertFalse(self.q.goals)
        self.assertIn('Saved.',d.handle(self.q,parse('confirm goal'),2,'confirm goal',now=self.now))
        self.q.poll(self.now)
        g=next(iter(self.q.goals.values()))
        self.assertTrue(g.pending)
        self.assertFalse(g.available(self.now))
        self.assertEqual(g.text,'open notes')

    def test_voice_default_and_explicit_autonomy(self):
        args=parse('start a mission to prepare a new document')
        self.assertEqual((args['mode'],args['action'],args['trigger']),('ask','mission','now'))
        phrase='create an automatic mission every four hours to check my downloads'
        args=parse(phrase)
        self.assertEqual((args['trigger'],args['value']),('interval','240'))
        d=Conversation()
        preview=d.handle(self.q,args,1,phrase)
        for word in ('paid follow-ups','confirm automatic goal','all displays'):
            self.assertIn(word,preview)
        with self.assertRaises(ValueError):
            local_command('confirm go',d.pending,self.q)
        with self.assertRaises(ValueError):
            local_command('confirm goal',d.pending,self.q)
        d.handle(self.q,parse('confirm automatic goal'),2,'confirm automatic goal')
        self.assertEqual(next(iter(self.q.goals.values())).mode,'auto')

    def test_real_file_trigger_no_model_no_self_loop(self):
        self.q.cap=0
        g=self.goal('change',str(self.folder),'organize')
        f=self.folder/'note.txt'
        f.write_text('first')
        self.now+=30
        self.q.poll(self.now)
        self.local()
        copied=self.folder/ms.SORTED/'Documents'/'note.txt'
        self.assertEqual(copied.read_text(),'first')
        self.reload()
        self.now+=900
        self.q.poll(self.now)
        self.assertFalse(self.q.goals[g.uid].pending)
        f.write_text('second version')
        self.now+=30
        self.q.poll(self.now)
        self.local()
        self.assertEqual(copied.read_text(),'first')
        self.assertEqual(f.read_text(),'second version')
        self.assertEqual(len(list(copied.parent.iterdir())),2)
        self.assertFalse(self.q.charges)

    def test_organizer_ignores_links_and_identical_copies(self):
        (self.folder/'a.pdf').write_text('abc')
        (self.folder/'.hidden').write_text('xyz')
        (self.folder/'link.txt').symlink_to(self.folder/'.hidden')
        self.goal(action='organize')
        self.assertIn('1 new',self.local().report)
        self.goal(action='organize')
        self.assertIn('0 new',self.local().report)
        self.assertEqual(len(list((self.folder/ms.SORTED/'Documents').iterdir())),1)

    def test_organizer_rejects_destination_link_and_partial_results(self):
        (self.folder/'a.jpg').write_text('abc')
        out=self.folder/ms.SORTED
        out.symlink_to(self.folder.parent)
        self.goal(action='organize')
        with self.assertRaises(jobs.Blocked):
            self.local()
        self.assertFalse((self.folder.parent/'Images').exists())

    def test_final_verification_at_budget_boundary(self):
        g=self.goal()
        self.desktop(dict(steps=['Save']),*[dict(self.click,x=i) for i in range(7)],self.step)
        self.assertEqual(len(self.calls),9)
        self.assertTrue(g.work.follow)
        self.assertFalse(g.work.complete)
        self.now+=900
        self.q.poll(self.now)
        self.desktop(self.verify)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(self.calls[0][0],ms.VERIFY)
        self.assertEqual(g.state,'done')

    def test_dismissing_followup_clears_progress(self):
        g=self.goal()
        self.desktop(self.plan,self.wait)
        self.now+=900
        self.q.poll(self.now)
        self.q.skip(g.uid,self.now)
        self.assertEqual(g.work,ms.Work())
        self.assertEqual(g.state,'done')

    def test_snapshot_rate_and_restart(self):
        self.goal('change',str(self.folder),'organize')
        with patch.object(gp,'fingerprint',wraps=ms.fingerprint) as fp:
            for i in range(1,61):
                self.q.poll(self.now+i)
            self.assertEqual(fp.call_count,2)
        self.reload()
        self.assertFalse(self.q.goals[self.uid].pending)

    def test_broken_checkpoint_rejected(self):
        with self.assertRaises(ValueError):
            ms.Work(steps=['find'],proofs=['a','b'])
        with self.assertRaises(ValueError):
            ms.Work(steps=['find'],complete=True)

    def test_mission_through_mcp_bridge_with_local_display_fixture(self):
        import mcp_desktop
        import test_action_sequence
        fixture=test_action_sequence.Sequence()
        fixture.setUp()
        fixture.d.permissions.return_value=True,True
        self.desk=mcp_desktop.Desktop(fixture.s)
        self.addCleanup(self.desk.close)
        g=self.goal()
        self.desktop(dict(steps=['Check the title']),dict(kind='click',x=250,y=500),
                     dict(kind='checkpoint',evidence='Title visible'),dict(verified=True,evidence='Title is present'))
        self.assertEqual(len(fixture.v.posts),3)
        self.assertEqual(self.desk.serial,3)
        self.assertEqual(g.state,'done')
        self.assertEqual(len(self.calls),4)
