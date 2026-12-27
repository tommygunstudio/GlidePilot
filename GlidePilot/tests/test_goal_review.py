"""Offline preview recovery through the same event queue as the real microphone."""
import sys
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

if sys.platform != 'darwin':
    raise unittest.SkipTest('Mac Voice goals')

import proactive_panel as panel
from goal_speech import local_command, parse
from proactive import Queue
from speech import Microphone
from voice_goals import Conversation, request

WATER = 'remind me to drink water in one minute'


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.q = Queue(Path(tmp.name)/'goals.json')
        self.addCleanup(self.q.close)
        p = self.p = panel.Proactive.__new__(panel.Proactive)
        p.store = self.q
        p.error = p.running = None
        p.p = Mock(stop=None)
        p.p.page = p.frame = Mock()
        p.voice_text, p.voice_heard, p.voice_status = Mock(), Mock(), Mock()
        p.review_buttons = []
        p.voice_turn = 0
        p.voice_deadline = time.monotonic()+120
        p.voice_dialog = Conversation()
        self.mic = p.listener = Microphone()
        for target, result in [('proactive_panel.jobs.unlocked',True),
                               ('proactive_panel.front_app','Finder'),('proactive_panel.button',Mock())]:
            stub = patch(target,return_value=result)
            stub.start()
            self.addCleanup(stub.stop)

    def hear(self,words,event='final',revision=None):
        self.mic.events.put((event, words, self.mic.revision if revision is None else revision))
        self.p.poll_voice(self.mic)
        return self.p.voice_dialog.pending

    def test_observed_failure_and_repeated_confirm(self):
        self.assertTrue(self.hear(WATER))
        self.hear('confirm go')
        self.hear('confirm goal')
        self.assertEqual([g.text for g in self.q.goals.values()],['drink water'])
        self.assertFalse(self.q.charges)

    def test_alternatives(self):
        for n,words in enumerate(('confirmed goal','confirm gold','save reminder')):
            self.hear(f'remind me in {n+1} minutes to walk')
            self.hear(words)
            self.assertEqual(len(self.q.goals),n+1)

    def test_misses_and_gaps_retain_exact_review(self):
        pending = self.hear(WATER)
        self.p.voice_text.insert.reset_mock()
        for event,words in [('partial','confirm goal'),('gap',True),('partial',''),
                            ('final','miss gold'),('final','yep'),('final','confirm'),
                            ('final','confirm goal later'),('final','please do not confirm goal'),
                            ('final','confirm automatic goal'),('final','delete goal one')]:
            self.assertIs(self.hear(words,event),pending)
            self.assertFalse(self.q.goals)
        self.p.voice_text.insert.assert_not_called()
        self.hear('confirm goal')
        self.assertEqual(len(self.q.goals),1)

    def test_cancel_and_negation(self):
        for words in ('cancel go','cancel goal','never mind','do not confirm goal',"don't confirm"):
            self.hear(WATER)
            self.assertIsNone(self.hear(words))
            self.hear('confirm go')
            self.hear('confirm goal')
            self.assertFalse(self.q.goals)

    def test_wrong_phrase_cannot_clear_automatic_preview(self):
        d = self.p.voice_dialog
        d.handle(self.q,request('create',action='desktop',mode='auto',text='Open Notes',
                                  trigger='front',value='Safari'),31,'create')
        pending = d.pending
        self.assertEqual(pending[1],'confirm automatic goal')
        for words in ('confirm goal','save reminder','confirm go','confirm automatic go'):
            self.assertIs(self.hear(words),pending)
            self.assertFalse(self.q.goals)
        self.hear('confirm automatic goal')
        self.assertEqual(len(self.q.goals),1)
        self.assertFalse(self.q.charges)

    def test_no_alias_for_paid_or_existing_goals(self):
        for proposal in ('create a brief every hour to review work',
                         'create a desktop task every hour to open Notes'):
            pending = self.hear(proposal)
            self.assertIs(self.hear('confirm go'), pending)
            self.hear('cancel')
        self.hear(WATER)
        self.hear('confirm goal')
        for proposal in ('delete goal drink water','pause goal drink water'):
            pending = self.hear(proposal)
            self.assertTrue(pending)
            self.assertIs(self.hear('confirmed goal'),pending)
            self.hear('cancel')
        self.q.enabled = False
        self.hear('remind me in ten minutes to stretch')
        self.hear('save reminder')
        self.hear('confirm go')
        self.assertFalse(self.q.enabled)
        self.assertEqual(len(self.q.goals),1)

    def test_expiry_not_extended_and_late_click_ignored(self):
        pending = self.hear(WATER)
        with patch('time.monotonic',return_value=pending[0]-1):
            self.assertIs(self.hear('confused'),pending)
        with patch('time.monotonic',return_value=pending[0]+1):
            self.p.review_click(self.mic,pending,'confirm goal')
            self.assertFalse(self.p.review_buttons)
            self.assertIsNone(self.hear('confirm goal'))
        self.assertFalse(self.q.goals)

    def test_button_uses_same_review_and_invalidates_stale_input(self):
        first = self.hear(WATER)
        self.p.review_click(self.mic,first,'cancel')
        second = self.hear('remind me in two minutes to stand')
        self.p.review_click(self.mic,first,'confirm goal')
        self.hear('confirm goal',revision=0)
        self.assertFalse(self.q.goals)
        self.p.review_click(self.mic,second,'confirm goal')
        self.assertEqual([g.text for g in self.q.goals.values()],['stand'])

    def test_stale_watch_setting_and_stop(self):
        pending = self.hear(WATER)
        self.q.enabled = True
        self.assertIsNone(self.hear('confirm go'))
        pending = self.hear(WATER)
        self.p.stop_voice()
        self.p.review_click(self.mic,pending,'confirm goal')
        self.assertIsNone(self.p.voice_dialog.pending)
        self.assertFalse(self.q.goals)

    def test_missing_in_and_no_global_alias(self):
        self.assertEqual(parse('remind me ten minutes to stretch'),
                         parse('remind me in ten minutes to stretch'))
        with self.assertRaises(ValueError):
            local_command('confirm go',None,self.q)
        with self.assertRaises(ValueError):
            parse('remind me some minutes to walk')
