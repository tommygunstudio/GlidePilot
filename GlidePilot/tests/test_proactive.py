"""Mac scheduling and execution without real inputs, personal files or API calls."""
from datetime import datetime
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

if sys.platform != 'darwin':
    raise unittest.SkipTest('Mac scheduler')

import proactive as gp
import proactive_actions as jobs
import proactive_panel as ui


class Goals(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'state'/'goals.json'
        self.now = datetime(2026,12,24,11,30).timestamp()
        self.q = gp.Queue(self.path)
        self.addCleanup(self.q.close)

    def goal(self, action='remind', mode='auto', trigger='interval', value='15'):
        g = gp.Goal('Example',trigger,value,action,mode)
        self.q.put(g,self.now)
        return self.q.goals[g.uid]

    def test_disabled_and_restart(self):
        self.assertFalse(self.q.enabled)
        self.assertFalse(self.path.exists())
        g = self.goal()
        self.q.poll(g.due)
        self.assertFalse(g.pending)
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)
        self.q.close()
        q = gp.Queue(self.path)
        self.addCleanup(q.close)
        self.assertEqual(q.goals[g.uid],g)
        self.assertFalse(q.enabled)

    def test_lock_and_late_second_instance(self):
        other = gp.Queue(self.path)
        self.addCleanup(other.close)
        self.goal()
        with self.assertRaises(OSError):
            gp.Queue(self.path)
        with self.assertRaises(OSError):
            other.save()
        self.assertTrue(other.fault)

    def test_corrupt_data_preserved(self):
        self.path.parent.mkdir()
        self.path.write_text('broken')
        with self.assertRaises(ValueError):
            gp.Queue(self.path)
        self.assertEqual(self.path.read_text(),'broken')

    def test_invalid_recurrence(self):
        for kind,v in [('once','2000-01-01 01:00'), ('daily','25:61'), ('interval','14'),
                       ('front',''), ('change','relative'), ('unknown','17')]:
            with self.assertRaises(ValueError):
                gp.schedule(kind,v,self.now)

    def test_daily_and_once(self):
        self.q.enabled = True
        daily = self.goal(trigger='daily',value='11:31')
        one = self.goal(trigger='once',value='2026-12-24 11:31')
        self.q.poll(self.now+59)
        self.assertFalse(one.pending)
        self.q.poll(self.now+60)
        self.assertTrue(one.pending)
        self.assertEqual(datetime.fromtimestamp(daily.due).day,25)
        self.q.claim(one.uid,self.now+60)
        with self.assertRaises(ValueError):
            self.q.claim(daily.uid,self.now+60)
        self.q.finish(one.uid,self.now+61,True,'ok')
        self.q.poll(self.now+86400*4)
        self.assertEqual(one.state,'done')
        self.assertFalse(one.pending)
        self.assertFalse(daily.available(self.now+86400*4))
        self.q.skip(daily.uid,self.now+86400*4)
        self.assertFalse(daily.pending)

    def test_coalesced_missed_intervals(self):
        self.q.enabled=True
        g = self.goal()
        self.q.poll(self.now+40000)
        self.assertEqual(g.pending,self.now+900)
        self.assertEqual(g.due,self.now+40900)
        with self.assertRaises(ValueError):
            self.q.claim(g.uid,self.now+40000)

    def test_notify_and_ask(self):
        self.q.enabled=True
        for mode in ('ask','notify'):
            g=self.goal(mode=mode)
            self.q.poll(self.now+900)
            with self.assertRaises(ValueError):
                self.q.claim(g.uid,self.now+900)
            if mode=='ask':
                self.q.claim(g.uid,self.now+900,manual=True)
                self.q.finish(g.uid,self.now+900,True,'ok')
            else:
                with self.assertRaises(ValueError):
                    self.q.claim(g.uid,self.now+900,manual=True)

    def test_app_edge_and_cooldown(self):
        self.q.enabled=True
        g=self.goal(trigger='front',value='Safari')
        self.q.poll(self.now,'Notes')
        self.assertFalse(g.pending)
        self.q.poll(self.now,'SAFARI')
        self.q.claim(g.uid,self.now)
        self.q.finish(g.uid,self.now,True,'ok')
        self.q.poll(self.now+1,'Safari')
        self.assertFalse(g.pending)
        self.q.poll(self.now+2,'Notes')
        self.q.poll(self.now+3,'Safari')
        self.assertTrue(g.pending)
        self.assertFalse(g.available(self.now+4))
        self.assertTrue(g.available(self.now+901))

    def test_file_event_survives_restart_without_replay(self):
        self.q.enabled=True
        f=self.path.parent.parent/'note.txt'
        g=self.goal(trigger='change',value=str(f))
        f.write_text('sample')
        self.q.poll(self.now+1)
        self.q.claim(g.uid,self.now+1)
        self.q.close()
        q=gp.Queue(self.path)
        self.addCleanup(q.close)
        q.poll(self.now+5000)
        self.assertEqual(q.goals[g.uid].state,'blocked')
        self.assertFalse(q.goals[g.uid].pending)

    def test_storage_failure_stops_dispatch(self):
        self.q.enabled=True
        g=self.goal()
        self.q.poll(g.due)
        with patch('proactive.os.replace',side_effect=OSError), self.assertRaises(OSError):
            self.q.claim(g.uid,g.pending)
        self.assertFalse(self.q.enabled)
        self.assertTrue(self.q.fault)

    def test_paid_limit_persists_and_local_work_is_free(self):
        self.q.enabled=True
        self.q.cap=1
        a,b,local = self.goal('brief'),self.goal('desktop'),self.goal()
        when=self.now+900
        self.q.poll(when)
        self.q.claim(a.uid,when)
        self.q.finish(a.uid,when,False,'uncertain')
        self.assertEqual(a.state,'blocked')
        self.q.close()
        q=gp.Queue(self.path)
        self.addCleanup(q.close)
        with self.assertRaises(ValueError):
            q.claim(b.uid,when)
        q.claim(local.uid,when)
        q.finish(local.uid,when,True,'ok')
        self.assertEqual(q.used(when),1)
        self.assertEqual(q.used(when+86400),0)

    def test_busy_and_full_autonomy_gate(self):
        self.q.enabled=True
        g=self.goal('desktop')
        pro=ui.Proactive.__new__(ui.Proactive)
        pro.p=p=Mock(stop=None,agent=None,typing_cancel=None)
        p.page=p.home
        p.win.grab_current.return_value=None
        p.provider.testing=False
        pro.running=None
        pro.store=self.q
        pro.error=''
        pro.start=Mock()
        pro.frame=Mock()
        with patch('proactive_panel.time.time',return_value=g.due),patch.object(jobs,'unlocked',return_value=True):
            for full,live,agent,control in [(False,None,None,True),(True,1,None,True),(True,None,1,True),
                                             (True,None,None,False),(True,None,None,True)]:
                pro.full,p.stop,p.agent=full,live,agent
                p.actions.get.return_value=control
                pro.next_tick=0
                pro.tick()
                self.assertFalse(pro.error)
                self.assertEqual(pro.start.call_count,int(full and not live and not agent and control))


class Actions(unittest.TestCase):
    def setUp(self):
        self.stop=threading.Event()
        self.goal=gp.Goal('Read the title','daily','12:00','desktop','auto')
        self.enterContext(patch.object(jobs,'unlocked',return_value=True))
        self.desk=Mock(view_id=5)
        self.desk.call.return_value=dict(isError=False,content=[{},dict(data='image')])

    def steps(self,answers):
        with patch.object(jobs,'request',side_effect=[json.dumps(a) for a in answers]),patch.object(self.stop,'wait'):
            return jobs.desktop_steps(self.goal,self.stop,'fake',self.desk)

    def test_verification_needs_new_image(self):
        result=self.steps([dict(kind='click',x=8,y=55),dict(kind='done',report='Visible title')])
        self.assertIn('Visible title',result)
        self.assertEqual([c.args[0] for c in self.desk.call.call_args_list],
                         ['desktop_observe','desktop_sequence','desktop_observe'])

    def test_same_input_and_unknown_action_refused(self):
        with self.assertRaises(jobs.Blocked):
            self.steps([dict(kind='click',x=8,y=55)]*2)
        with self.assertRaises(jobs.Blocked):
            self.steps([dict(kind='shell',text='bad')])
        self.assertEqual(sum(c.args[0]=='desktop_sequence' for c in self.desk.call.call_args_list),1)

    def test_uncertain_delivery_is_terminal(self):
        self.desk.call.side_effect=[self.desk.call.return_value,dict(isError=True)]
        with self.assertRaises(jobs.Blocked):
            self.steps([dict(kind='type',text='ok')])
        self.assertEqual(self.desk.call.call_count,2)

    def test_step_budget(self):
        with self.assertRaisesRegex(jobs.Blocked,'limit'):
            self.steps([dict(kind='click',x=i,y=2) for i in range(9)])
        self.assertEqual(self.desk.call.call_count,17)

    def test_cancel_during_inference(self):
        def cancel(*args):
            self.stop.set()
            return '{"kind":"click","x":1,"y":2}'
        with patch.object(jobs,'request',side_effect=cancel),self.assertRaises(jobs.Blocked):
            jobs.desktop_steps(self.goal,self.stop,'fake',self.desk)
        self.assertEqual(self.desk.call.call_count,1)

    def test_locked_no_capture(self):
        with patch.object(jobs,'unlocked',return_value=False), self.assertRaises(jobs.Blocked):
            self.steps([])
        self.desk.call.assert_not_called()

    def test_shortcut_identifier_only(self):
        uid='33333333-1111-2222-3333-444444444444'
        target='Demo|'+uid
        with patch.object(jobs,'shortcuts',return_value=[target]),patch.object(jobs.subprocess,'Popen') as run:
            run.return_value.__enter__.return_value.returncode=0
            jobs.run_shortcut(target,self.stop)
            self.assertEqual(run.call_args.args[0],['/usr/bin/shortcuts','run',uid])
            with self.assertRaises(jobs.Blocked):
                jobs.run_shortcut('Different|'+uid,self.stop)
            self.assertEqual(run.call_count,1)

    def test_brief_bounds_and_no_credentials_in_payload(self):
        with TemporaryDirectory() as tmp,patch('providers.post_json') as post:
            post.return_value=dict(status='completed',output=[dict(type='message',
                content=[dict(type='output_text',text='saved fake-key')])])
            f=Path(tmp)/'test.txt'
            f.write_text('a'*12001+'out-of-range')
            self.goal.action='brief'
            self.goal.target=str(f)
            result=jobs.run(self.goal,self.stop,'fake-key')
            self.assertNotIn('fake-key',result)
            payload=post.call_args.args[1]
            self.assertFalse(payload['store'])
            self.assertNotIn('fake-key',json.dumps(payload))
            self.assertNotIn('out-of-range',json.dumps(payload))
            self.assertEqual(post.call_count,1)
            f.unlink()
            f.symlink_to(Path(tmp)/'other')
            with self.assertRaises(OSError):
                jobs.run(self.goal,self.stop,'fake-key')

    def test_desktop_cleanup_preserves_success(self):
        driver = Mock()
        driver.permissions.return_value = (True,True)
        cancel = self.desk.s.cancel
        with patch('mcp_desktop.create',return_value=self.desk), patch.object(
                jobs, 'request', return_value='{"kind":"done","report":"Title visible"}'):
            result = jobs.run(self.goal,self.stop,'fake',driver)
        self.assertIn('Title visible',result)
        self.desk.close.assert_called_once()
        self.assertIs(self.desk.s.cancel,cancel)
        self.assertFalse(self.stop.is_set())

    def test_cannot_launch_self_or_shell(self):
        with patch('mac_actions.open_app') as launch:
            for name in ('GlidePilot','Terminal.app','Script Editor'):
                with self.assertRaises(jobs.Blocked):
                    self.steps([dict(kind='open',app=name)])
            launch.assert_not_called()

    def test_menu_stop_is_bound_to_running_task(self):
        import menu_bar
        p=Mock(agent=None,stop=None,typing_cancel=None)
        p.goal_running.return_value=True
        p.proactive.running=self.stop
        menu=SimpleNamespace(p=p)
        previous=menu_bar.session_token(p)
        p.proactive.running=threading.Event()
        menu_bar.MenuBar.dispatch(menu,'end',previous)
        p.end.assert_not_called()
        menu_bar.MenuBar.dispatch(menu,'end',menu_bar.session_token(p))
        p.end.assert_called_once()


class VoiceHelp(unittest.TestCase):
    def test_voice_explains_goals_without_delegating_or_claiming_access(self):
        from live_desktop import config
        for actions, guidance in ((True,False),(False,True),(False,False)):
            session = config(actions, guidance=guidance)
            for phrase in ('Settings → Proactive Mode → New goal', 'Watch goals', 'Full autonomy · until quit',
                           'Live cannot inspect, create or enable goals', 'Control my Mac', '3 runs per 24 hours'):
                self.assertIn(phrase, session['instructions'])
            self.assertNotIn('Proactive Mode',str(session['delegation']))

    def test_live_knows_installed_features_and_current_access(self):
        import action_models, action_provider
        from app_version import MAC_BUILD
        from display_map import DesktopMap
        from live_desktop import DesktopSource
        displays = DesktopMap([(1, True, (0, 0, 1280, 800))])
        for control in (True,False):
            for claude in (True,False):
                src = DesktopSource(Mock(platform='mac'),displays,None,control,Mock(),threading.Event())
                self.addCleanup(src.close)
                src.action_model = action_models.AUTO
                if claude:
                    src.claude_model = action_provider.SONNET
                    src.claude_key = 'sk-ant-'+'x'*32
                src.model_chat = control
                src.speaker.enable(control)
                session = src.session()
                prompt = session['instructions']
                worker = 'Claude Sonnet 5.6' if claude else 'Auto' if control else 'Terra'
                for phrase in (f'GlidePilot Mac build {MAC_BUILD}', 'worker '+worker,
                               'control, GPT Live' if control else 'view-only tutor, GPT Live',
                               'direct chat on' if control else 'direct chat off',
                               'Spoken responses is separate',
                               'history search off', 'project notes off', 'task memory off',
                               'Proactive Mode', 'MCP Server', 'Local Navigation', 'End & mute'):
                    self.assertIn(phrase,prompt)
                self.assertNotIn('sk-ant-',prompt)
                self.assertNotIn('At connection start',str(session['delegation']))

    def test_memory_flags_do_not_share_notes_or_goals(self):
        from live_desktop import mac_capabilities
        src=Mock(actions=True,claude_model=None,guidance=False,search_history=True,
                 projects=SimpleNamespace(failed=False,writable=True,text='sensitive sample'),
                 memory=Mock(),model_chat=False)
        features=mac_capabilities(src,'auto')
        self.assertIn('project notes read/write', features)
        self.assertIn('history search on', features)
        self.assertNotIn('sensitive sample',features)
        src.projects.writable=False
        self.assertIn('project notes context only',mac_capabilities(src,'auto'))


class SyntheticDesktop(unittest.TestCase):
    def test_observe_click_and_reobserve_through_native_bridge(self):
        import mcp_desktop
        import test_action_sequence
        fixture=test_action_sequence.Sequence()
        fixture.setUp()
        fixture.d.permissions.return_value=True,True
        desktop=mcp_desktop.Desktop(fixture.s)
        self.addCleanup(desktop.close)
        goal=gp.Goal('Check the title','daily','09:00','desktop','auto')
        responses=['{"kind":"click","x":250,"y":500}', '{"kind":"done","report":"Title visible"}']
        with patch.object(jobs,'unlocked',return_value=True), patch.object(
                jobs,'request',side_effect=responses) as infer:
            result=jobs.desktop_steps(goal,threading.Event(),'fake',desktop)
        self.assertEqual(len(fixture.v.posts),3)
        self.assertEqual(infer.call_count,2)
        self.assertEqual(desktop.serial,2)
        self.assertIn('Title visible', result)
