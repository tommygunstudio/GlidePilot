"""Reminder delivery is local. Fake the clock and native outputs, never the queue."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock,patch

if sys.platform != 'darwin':
    raise unittest.SkipTest('Mac reminders')

from proactive import AlertSettings, Goal, Queue
from proactive_panel import Proactive
from reminder_alerts import Alerts, MacAudio, utterance


class Delivery(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name)/'goals.json'
        self.q = Queue(self.file)
        self.addCleanup(self.q.close)
        self.q.enabled = True
        self.now = 1800000000
        self.g = self.add()
        self.q.poll(self.now)
        self.audio = Mock()
        self.card = Mock(last=None)
        self.alerts = Alerts(self.audio,lambda events:self.card)
        self.enterContext(patch('diagnostics.current'))

    def add(self,name='Read a chapter',kind='interval',value='15',mode='notify'):
        g = Goal(name,kind,value,'remind',mode)
        self.q.put(g,self.now-900)
        return self.q.goals[g.uid]

    def sync(self,n=0,allowed=True):
        self.alerts.sync(self.q,self.now+n,allowed)

    def click(self,op):
        self.alerts.events.append((op,self.alerts.selected,tuple(self.alerts.last)))
        return self.alerts.action(self.q,self.now)

    def test_repeat_only_at_interval_without_catchup(self):
        self.sync()
        self.sync(299)
        self.audio.add.assert_called_once()
        self.sync(300)
        self.sync(1200)
        self.sync(1201)
        self.assertEqual(self.audio.add.call_count,3)
        self.assertTrue(self.g.pending)
        self.assertFalse(self.q.charges)

    def test_repeat_off_and_disabled_visual(self):
        self.q.alerts = AlertSettings(repeat=0,banner=False)
        self.sync()
        self.sync(86400)
        self.audio.add.assert_called_once()
        self.card.show.assert_not_called()

    def test_snooze_interval_and_settings_survive_restart(self):
        self.q.alerts = AlertSettings(speech=False,snooze=2,repeat=1)
        self.sync()
        self.assertTrue(self.click('snooze'))
        self.q.close()
        self.q = Queue(self.file)
        self.addCleanup(self.q.close)
        self.assertEqual(self.q.alerts,AlertSettings(speech=False,snooze=2,repeat=1))
        self.q.poll(self.now+119)
        self.sync(119)
        self.audio.add.assert_called_once()
        self.q.poll(self.now+120)
        self.sync(120)
        self.assertEqual(self.audio.add.call_count,2)
        self.assertTrue(self.click('dismiss'))
        self.assertEqual(self.q.goals[self.g.uid].due,self.now+900)
        self.q.poll(self.now+900)
        self.sync(900)
        self.assertEqual(self.audio.add.call_count,3)

    def test_one_off_dismiss_no_second_delivery(self):
        self.g.trigger = 'once'
        self.g.due = 0
        self.sync()
        self.assertTrue(self.click('dismiss'))
        self.q.poll(self.now+4000)
        self.sync(4000)
        self.assertEqual(self.g.state,'done')
        self.audio.add.assert_called_once()
        self.card.hide.assert_called()

    def test_two_goals_next_and_double_click(self):
        g2 = self.add('Another')
        self.q.poll(self.now)
        self.sync()
        self.assertEqual(self.audio.add.call_count,2)
        self.click('next')
        self.sync()
        self.assertEqual(self.alerts.selected[0],g2.uid)
        self.alerts.events.append(('dismiss',self.alerts.selected,tuple(self.alerts.last)))
        self.click('dismiss')
        self.sync()
        self.assertFalse(self.alerts.action(self.q,self.now))
        self.assertTrue(self.g.pending)
        self.assertFalse(g2.pending)

    def test_stale_action_cannot_dismiss_later_occurrence(self):
        self.sync()
        self.q.skip(self.g.uid,self.now)
        self.q.poll(self.now+900)
        self.assertFalse(self.click('dismiss'))
        self.assertEqual(self.g.pending,self.now+900)

    def test_locked_and_disabled_wait(self):
        self.sync(allowed=False)
        self.q.enabled = False
        self.sync()
        self.audio.add.assert_not_called()
        self.card.show.assert_not_called()
        self.q.enabled = True
        self.sync(30)
        self.audio.add.assert_called_once()
        self.sync(31,False)
        self.card.hide.assert_called()
        self.audio.stop.assert_called()

    def test_capture_and_listener_defer_without_losing_alert(self):
        pro = Proactive.__new__(Proactive)
        pro.listener = pro.running = None
        pro.alerts,pro.store,pro.error = self.alerts,self.q,''
        pro.p = p = Mock(stop=None,agent=None,typing_cancel=None)
        with patch('proactive_panel.jobs.unlocked',return_value=True):
            for obj,attr in ((pro,'listener'),(p,'stop'),(p,'agent'),(pro,'running'),(p,'typing_cancel')):
                setattr(obj,attr,True)
                pro.deliver(self.now)
                setattr(obj,attr,None)
            self.audio.add.assert_not_called()
            pro.deliver(self.now)
            self.audio.add.assert_called_once()

    def test_nonreminders_never_spoken_or_run(self):
        self.g.action = 'brief'
        self.sync()
        self.audio.add.assert_not_called()
        self.card.show.assert_not_called()
        with self.assertRaises(ValueError):
            self.q.snooze(self.g.uid,self.now)

    def test_rearm_clears_snooze(self):
        self.q.snooze(self.g.uid,self.now)
        self.q.put(self.g,self.now)
        self.assertFalse(self.q.snoozes)

    def test_legacy_pending_load(self):
        data = json.loads(self.file.read_text())
        for name in ('snoozes','alerts'):
            del data[name]
        self.q.close()
        self.file.write_text(json.dumps(data))
        self.q = Queue(self.file)
        self.addCleanup(self.q.close)
        self.sync()
        self.audio.add.assert_called_once()
        self.card.show.assert_called_once()

    def test_invalid_interval(self):
        for kwargs in (dict(repeat=-1),dict(repeat=True),dict(snooze=0),dict(speech=1)):
            with self.assertRaises(ValueError):
                AlertSettings(**kwargs)


class Audio(unittest.TestCase):
    def test_independent_channels_private_speech(self):
        for speech,chime in ((True,False),(False,True),(True,True),(False,False)):
            with patch('subprocess.Popen') as launch, patch('diagnostics.current'):
                a = MacAudio()
                launch.return_value.poll.return_value = 0
                a.add(1,'private [[rate 900]] text',AlertSettings(speech=speech,chime=chime))
                for _ in range(3):
                    a.pump({1})
                self.assertEqual(launch.call_count,int(speech)+int(chime))
                commands=[c.args[0][0] for c in launch.call_args_list]
                self.assertEqual('/usr/bin/say' in commands,speech)
                self.assertEqual('/usr/bin/afplay' in commands,chime)
                self.assertNotIn('private',str(launch.call_args_list))
                self.assertNotIn('[[',utterance('private [[rate 900]] text'))

    def test_stop_cancels_current_and_waiting_sounds(self):
        with patch('subprocess.Popen') as launch:
            launch.return_value.poll.return_value = None
            a = MacAudio()
            a.add(1,'sample',AlertSettings())
            a.pump({1})
            a.stop()
            launch.return_value.terminate.assert_called_once()
            self.assertFalse(a.queue)
            self.assertIsNone(a.process)
