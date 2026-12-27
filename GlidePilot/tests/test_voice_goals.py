"""On-device and delegated voice schedules. No API or real desktop input."""
import asyncio
import json
from pathlib import Path
import sys
import time
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch

if sys.platform!='darwin':
    raise unittest.SkipTest('Mac voice goals')
import proactive as gp
from proactive_panel import Proactive
from goal_speech import parse
from voice_goals import Conversation, LiveGoals, NAME, request


class Dialog(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'goals.json'
        self.q=gp.Queue(self.path)
        self.addCleanup(self.q.close)
        self.d=Conversation()
        self.turn=0
        self.now=1800000000

    def say(self,words,**args):
        self.turn+=1
        return self.d.handle(self.q,request(**args) if args else parse(words,self.now),self.turn,words,now=self.now)

    def create(self):
        self.assertIn('Proposed',self.say('remind me daily at nine am to stretch'))
        self.assertFalse(self.path.exists())
        self.assertIn('Saved.',self.say('confirm goal'))
        return next(iter(self.q.goals))

    def test_local_lifecycle_restart(self):
        uid=self.create()
        self.assertTrue(self.q.enabled)
        self.assertIn('1. stretch',self.say('list my goals'))
        for command,state in [('pause','paused'),('resume','ready')]:
            self.say(command+' goal one')
            self.assertIn(state,self.say('confirm goal'))
        self.say('reschedule goal 1-2 in 1 minute')
        self.say('confirm goal')
        self.assertEqual(self.q.goals[uid].trigger,'once')
        self.say('rename goal one to walk')
        self.say('confirm goal')
        self.q.close()
        q=gp.Queue(self.path)
        self.addCleanup(q.close)
        self.assertEqual(q.goals[uid].text,'walk')
        self.q=q
        q.poll(q.goals[uid].due)
        self.assertIn('due',self.say('show goal walk'))
        self.say('dismiss goal one')
        self.assertIn('done',self.say('confirm goal'))
        self.say('delete goal one')
        self.assertIn('Deleted',self.say('confirm goal'))
        self.assertFalse(q.goals)

    def test_timing_and_events(self):
        for cmd,kind,value in [('every two hours','interval','120'),('every day at 9 a.m.','daily','09:00'),
                              ('daily at twelve PM','daily','12:00'),('daily at 12:15 am','daily','00:15'),
                              ('when i open safari','front','safari')]:
            item=parse('remind me '+cmd+' to walk',self.now)
            self.assertEqual((item['trigger'],item['value']),(kind,value))
        self.assertEqual(parse('remind me to walk tomorrow at ten am',self.now)['trigger'],'once')
        self.assertEqual(parse('create a brief every hour to check work')['mode'],'ask')
        with self.assertRaises(ValueError):parse("don't remind me in five minutes to walk")

    def test_no_confirmation_on_same_turn_or_expired(self):
        self.say('remind me in one minute to stretch')
        result=self.d.handle(self.q,request('confirm'),self.turn,'confirm goal')
        self.assertIn('already handled',result)
        with patch('voice_goals.time.monotonic',return_value=time.monotonic()+90):
            self.assertIn('expired',self.say('confirm goal'))
        self.assertFalse(self.q.goals)

    def test_unconfirmed_cancel_and_duplicate(self):
        self.say('remind me in one minute to stretch')
        self.say('cancel goal')
        self.assertIn('No change',self.say('confirm goal'))
        self.create()
        self.assertIn('already exists',self.say('remind me daily at nine am to stretch'))
        self.assertIn('No change',self.say('confirm goal'))

    def test_ambiguous_and_renumbered(self):
        uid=self.create()
        self.say('remind me daily at ten am to stretch')
        self.say('confirm goal')
        self.assertIn('Several',self.say('delete goal stretch'))
        self.say('list goals')
        self.say('delete goal one')
        del self.q.goals[uid]
        self.assertIn('changed',self.say('confirm goal'))
        self.assertIn('List goals first',self.say('delete goal one'))
        self.assertEqual(len(self.q.goals),1)

    def test_automatic_requires_specific_confirmation(self):
        args=dict(op='create',action='desktop',text='Open Notes',trigger='front',value='Safari',mode='auto')
        self.assertIn('confirm automatic goal',self.say('create',**args))
        self.assertIn('No change',self.say('confirm goal'))
        self.say('create',**args)
        self.assertIn('Saved',self.say('confirm automatic goal'))
        self.assertEqual(self.q.charges,[])
        self.assertNotIn('full',json.loads(self.path.read_text()))

    def test_target_validation_and_no_reports_in_listing(self):
        self.create()
        goal=next(iter(self.q.goals.values()))
        goal.history=[[0,'done','sensitive details']]
        self.assertNotIn('sensitive details',self.say('list goals'))
        self.assertIn('No change',self.say('edit',op='edit',goal='stretch',action='brief',target='/missing.txt'))
        self.assertIn('No change',self.say('edit',op='edit',goal='stretch',trigger='interval',value='1'))

    def test_automatic_approval_cannot_be_inferred(self):
        self.create()
        self.say('delete goal stretch')
        self.assertIn('No change',self.say('Do not confirm goal',op='confirm'))
        self.assertTrue(self.q.goals)

    def test_failed_storage_no_success(self):
        self.say('remind me in one minute to stretch')
        with patch('proactive.os.replace',side_effect=OSError),self.assertRaises(OSError):
            self.say('confirm goal')
        self.assertTrue(self.q.fault)
        self.assertFalse(self.q.enabled)


class Wire(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        import test_visual_loop
        v=test_visual_loop.Visual()
        v.setUp()
        self.s,self.c=v.s,v.c
        self.addCleanup(self.s.close)
        self.s.voice_goals=LiveGoals()
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.q=gp.Queue(Path(tmp.name)/'goals.json')
        self.addCleanup(self.q.close)
        self.p=Proactive.__new__(Proactive)
        self.p.error=''
        self.p.running=None
        self.p.store=self.q
        self.p.p=Mock(source=self.s,stop=self.s.stop)
        self.p.p.page=self.p.p.live
        self.enterContext(patch('proactive_panel.jobs.unlocked',return_value=True))
        self.enterContext(patch('proactive_panel.front_app',return_value='Notes'))
        self.s.report=lambda k,v:self.p.receive_live(*v) if k=='goal_request' else None
        self.sent=0

    def hear(self,words):
        self.c.message(json.dumps(dict(type='session.input_transcript.delta',delta=words)))
        self.assertIsNone(self.c.error)

    async def send(self,args):
        self.sent+=1
        self.s.delegated()
        item=dict(type='function_call',name=NAME,call_id='gp'+str(self.sent),arguments=json.dumps(args))
        self.c.message(json.dumps(dict(type='response.event',event=dict(type='response.output_item.done',item=item))))
        await asyncio.gather(*list(self.c.work))
        self.assertIsNone(self.c.error)
        output=json.loads(self.c.channel.send.call_args_list[-2].args[0])['item']['output']
        return json.loads(output)['result']

    async def test_real_dispatch_and_caption_alone_cannot_commit(self):
        self.hear('Remind me in ten minutes to stretch')
        self.assertIn('Proposed',await self.send(parse('remind me in ten minutes to stretch')))
        self.hear('Confirm goal.')
        self.assertFalse(self.q.goals)
        self.assertIn('Saved.',await self.send(request('confirm')))
        self.assertEqual(len(self.q.goals),1)
        self.s.screen.get.assert_not_called()
        self.s.driver.execute.assert_not_called()

    async def test_false_confirmation_and_interruption(self):
        self.hear('Remind me to stretch')
        await self.send(parse('remind me in ten minutes to stretch'))
        self.hear('No, skip that')
        self.assertIn('No change',await self.send(request('confirm')))
        self.assertFalse(self.q.goals)
        self.hear('Make that a daily reminder')
        await self.send(parse('remind me daily at nine am to stretch'))
        self.hear('Confirm goal')
        task=asyncio.create_task(self.send(request('confirm')))
        await asyncio.sleep(.05)
        self.s.stop.set()
        await task
        self.assertFalse(self.q.goals)

    async def test_mute_expires_proposal(self):
        self.hear('Remind me in ten minutes to stretch')
        await self.send(parse('remind me in ten minutes to stretch'))
        self.s.mic.mute_epoch+=1
        self.hear('Confirm goal')
        self.assertIn('No pending proposal',await self.send(request('confirm')))
        self.assertFalse(self.q.goals)

    async def test_compact_session_excludes_desktop_and_history(self):
        self.s.goals_only=True
        self.s.memory=Mock()
        session=self.s.session()
        opts=session['delegation']['responses']
        self.assertEqual([t['name'] for t in opts['tools']],[NAME])
        self.s.memory.configure.assert_not_called()
        self.assertEqual(self.s.picture().size,(640,360))
        self.s.screen.get.assert_not_called()
        item=dict(type='function_call',name='mac_control',call_id='x',arguments='{}')
        self.s.backend(self.c,dict(type='response.output_item.done',item=item))
        self.assertFalse(self.c.work)
        self.assertNotIn('x',self.s.calls)

    async def test_normal_control_and_claude(self):
        from claude_worker import tools_for
        from action_provider import HAIKU
        session=self.s.session()
        self.assertIn(NAME,[t['name'] for t in session['delegation']['responses']['tools']])
        self.assertNotIn('Live cannot inspect',session['instructions'])
        self.s.claude_model=HAIKU
        self.s.claude_key='sk-ant-'+'x'*32
        self.s.session()
        self.assertIn(NAME,[t['name'] for t in tools_for(self.s.claude_options)])
