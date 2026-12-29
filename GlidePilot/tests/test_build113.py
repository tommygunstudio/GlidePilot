"""Session continuity. Real dispatch with synthetic screens, AX, speech and providers."""
import asyncio
import json
import time
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

import claude_worker
import file_service
import goal_context
import public_lookup
import test_claude
import test_continuity
import test_follow_through
import test_goal_context
import test_spoken_search
from test_action_sequence import step, click
from test_claude import tool, answer
from test_files import args, parse


class Continuity(unittest.IsolatedAsyncioTestCase):
    async def test_lost_receipt_even_after_delegation_and_observation(self):
        for phrase in ('I meant what I said','You missed one.','It wasn’t updated.',
                       'Was it applied?', 'No, the other one.', 'Actually, the other one.',
                       'Make it shorter.', 'That didn’t work.'):
            for split in (False,True):
                for visual in (True,False):
                    with self.subTest(phrase=phrase,split=split,visual=visual):
                        await self.attempt(phrase,split,visual)

    async def attempt(self,phrase,split,visual):
        t=test_goal_context.Ownership()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)
        t.s.visual=visual
        t.speech('Type into the editor')
        t.delegate()
        await t.check('Edit the test document. Keep it unsent.')
        if visual:await t.f.run_plan(step('observe','Screen'))
        def first(*args):
            a,b=phrase.split(' ',1)
            t.speech(a,' '+b) if split else t.speech(phrase)
            return 'Delivered stale private result'
        with patch.object(t.s.controls,'run',side_effect=first) as action:
            t.f.send(step('type',text='sample'))
            await asyncio.gather(*list(t.c.work))
            action.assert_called_once()
        t.delegate()
        self.assertTrue(t.s.goal.unresolved)
        self.assertIn('type unconfirmed',await t.check())
        self.assertNotIn('private result',str(t.c.channel.send.call_args_list))
        if visual:await t.f.run_plan(step('observe','Screen'))
        with patch.object(t.s.controls,'run') as second:
            out=await t.f.run_plan(step('type',text='sample'))
            self.assertEqual(out['status'],'blocked')
            second.assert_not_called()
        self.assertFalse(t.f.v.posts)
        t.s.goal.reset()
        self.assertTrue(t.s.goal.unresolved)

    async def test_status_and_either_or_never_release_input(self):
        t=test_goal_context.Ownership()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)
        for text in ('Was it applied?', 'How’s it going?', 'Continue'):
            t.event('session.output_transcript.delta',delta='Publish it or leave Connect off?')
            t.speech(text)
            t.delegate()
            await t.f.run_plan(step('observe','Screen'))
            self.assertEqual((await t.f.run_plan(click()))['status'],'blocked')
        self.assertFalse(t.f.v.posts)

    def test_setting_answer_is_distinct_from_a_stop(self):
        for words in ('Leave it off.', 'No, leave it off for now.', 'Keep it private.', 'Leave it unsent.'):
            self.assertEqual(goal_context.cue(words),'followup')
            self.assertFalse(claude_worker.interrupt_only(words))
        for words in ('Leave it', 'Leave it for now', 'Stop now', 'Leave it off, stop'):
            self.assertTrue(claude_worker.interrupt_only(words))

    async def test_stale_setting_reply_only_observes(self):
        t=test_goal_context.Ownership()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)
        t.speech('Set up the project')
        t.delegate()
        await t.f.run_plan(step('observe','Screen'))
        t.event('session.output_transcript.delta',delta='Publish the project or leave it off?')
        t.speech('Leave it',' off.')
        t.delegate()
        t.f.v.image.paste('red',(0,0,500,500))
        await t.f.run_plan(step('observe','Screen'))
        self.assertEqual((await t.f.run_plan(click()))['status'],'blocked')
        self.assertFalse(t.f.v.posts)

    def test_setup_status(self):
        self.assertRegex('T3 Connect still shows enabling, so completion isn’t confirmed yet.',goal_context.PENDING)
        self.assertRegex('T3 Connect is enabled, and the environment is published.',goal_context.COMPLETE)


class Transfers(unittest.TestCase):
    setUp=test_continuity.Downloads.setUp
    start=test_continuity.Downloads.start
    complete=test_continuity.Downloads.complete
    run_file=test_continuity.Downloads.run_file

    def test_old_and_substring_are_not_transfers(self):
        self.final.write_text('before')
        time.sleep(.003)
        self.fs.before_input(None)
        self.final.touch()
        (self.folder/'Budget3-summary.txt').write_text('unrelated')
        with patch('file_service.START_SECONDS',0):
            for name in ('example','T3'):
                self.assertIn('download_missing',self.run_file(name=name))

    def test_duplicate_and_stalled(self):
        self.start()
        with patch('file_service.STALL_SECONDS',.025):
            self.assertIn('download_stalled',self.run_file())
        (self.folder/'Example-2.dmg').write_text('unrelated')
        self.assertIn('download_ambiguous',self.run_file())
        self.assertFalse(self.fs.refs)

    def test_unmatched_rename_does_not_become_the_download(self):
        self.start()
        def rename(*args):
            if self.partial.exists():
                self.complete()
                self.final.rename(self.folder/'Example-2.dmg')
        self.source.report.side_effect=rename
        with patch('file_service.WAIT_SECONDS',.065):
            self.assertIn('download_pending',self.run_file())
        self.assertFalse(self.fs.refs)

    def test_app_category_validates_ref_before_open(self):
        self.final.write_text('plain file')
        ref=self.fs.record(file_service.Item.capture(self.final))['ref']
        def launch(ref):
            a=file_service.file_args(args('open',ref,category='app'))
            return self.fs.run(a,self.cancel,time.monotonic()+2)
        with patch('file_service.subprocess.run',return_value=Mock(returncode=0)) as run:
            self.assertIn('not_app',launch(ref))
            run.assert_not_called()
            app=self.folder/'Example.app'
            app.mkdir()
            self.source.driver.workspace.runningApplications.return_value=[]
            with patch('file_service.time.sleep'):
                self.assertIn('Requested open',launch(self.fs.record(file_service.Item.capture(app))['ref']))
            run.assert_called_once()

    def test_delayed_transfer_switch_focus_and_lost_open_reply(self):
        origin=(100,(21,(0,0,500,500)))
        self.fs.before_input(SimpleNamespace(keyboard=origin))
        self.start()
        self.source.report.side_effect=lambda *a:self.complete() if self.partial.exists() else None
        with patch('proactive_actions.unlocked',return_value=True):
            ref=parse(self.run_file())['items'][0]['ref']
        self.assertGreater(self.fs.wait_credit,0)
        with patch('file_service.subprocess.run',return_value=Mock(returncode=0)) as run, \
             patch('proactive_actions.unlocked',return_value=True),patch('visual_loop.focus') as focus:
            focus.return_value=(202,origin[1])
            self.assertIn('transfer_focus',self.run_file('open','',ref))
            run.assert_not_called()
            focus.return_value=origin
            self.assertIn('macOS accepted',self.run_file('open','',ref))
            self.assertIn('download_opened',self.run_file('open','',ref))
            run.assert_called_once()
            with patch('file_service.START_SECONDS',0):
                self.assertIn('download_missing',self.run_file())


class Selection(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=test_claude.Client.asyncSetUp
    hear=test_claude.Client.hear
    start=test_claude.Client.start
    utterance=test_claude.Client.utterance
    live_reply=test_claude.Client.live_reply
    sent=test_claude.Client.sent

    async def ask(self):
        self.api.return_value=answer('Should I select all three as projects?')
        await self.start()
        self.live_reply('Should I select all three as projects?')
        self.utterance('Okay')
        self.assertTrue(self.s.goal.selection)

    async def test_changed_list_no_click(self):
        await self.ask()
        self.f.v.image.paste('red',(0,0,500,500))
        self.api.return_value=tool('mac_control',dict(actions=[click()]))
        await self.start('second')
        self.assertFalse(self.f.v.posts)
        self.assertIn('changed',self.sent()[-1]['content'])

    async def test_only_looked_then_finish_same_task_without_prompt(self):
        await self.ask()
        selected={150}
        def draw(q,event):
            self.f.v.posts.append(event)
            if len(self.f.v.posts)%3==0:
                x=250 if len(self.f.v.posts)==3 else 350
                selected.add(x)
                px,py=int(x*self.f.v.image.width/1000),self.f.v.image.height//2
                self.f.v.image.paste('blue',(px,py,px+20,py+15))
        self.f.d.q.CGEventPost.side_effect=draw
        self.api.side_effect=[
            tool('mac_control',dict(actions=[step('observe','Screen')]),'look'),
            answer('I will select the folders.'),
            tool('mac_control',dict(actions=[click(250)]),'two'),
            tool('mac_control',dict(actions=[click(350)]),'three'),
            tool('mac_control',dict(actions=[step('finish_task',text='All three selected')]),'finish')]
        await self.start('second')
        self.assertEqual(selected,{150,250,350})
        self.assertIn('All three selected',self.sent()[-1]['content'])
        self.assertEqual(len(self.f.v.posts),6)
        self.start('duplicate')
        self.assertEqual(len(self.f.v.posts),6)

    async def test_no_time_credit_for_missing_download(self):
        worker=self.c.claude
        files=self.s.controls.files
        now=asyncio.get_running_loop().time()
        self.c.deadline=now+62
        use={'name':'mac_files','input':args('wait_download','Downloads','Example')}
        with patch.object(worker,'tool',return_value=[]):
            async with asyncio.timeout(5) as timer:
                await worker.observe_transfer(1,use,timer,now+5)
                self.assertEqual(timer.when(),now+5)
        async def wait(*args):
            files.wait_credit=36.834
            files.observer(36.834)
            return []
        with patch.object(worker,'tool',side_effect=wait):
            async with asyncio.timeout(5) as timer:
                await worker.observe_transfer(1,use,timer,now+5)
                self.assertAlmostEqual(timer.when(),now+41.834)
                await worker.observe_transfer(1,use,timer,timer.when())
                self.assertEqual(timer.when(),self.c.deadline)
                self.assertEqual(worker.passive_seconds,60)


class Public(unittest.IsolatedAsyncioTestCase):
    setUp=test_spoken_search.Replay.setUp
    setup_control=test_spoken_search.Replay.setup_control
    connect=test_spoken_search.Replay.connect
    start=test_spoken_search.Replay.start
    reply=test_spoken_search.Replay.reply
    hear=test_spoken_search.Replay.hear

    async def test_sources_from_verified_answer_no_second_search(self):
        self.setup_control()
        await self.connect()
        self.request.return_value['content'][1]['text']='Python 3.13.0 was released on October 7, 2024.'
        self.hear('Find the release date for Python 3.13')
        await self.start()
        self.reply('The source confirms it.')
        self.hear('Where did you get that?')
        await self.start(name='source')
        self.request.assert_awaited_once()
        self.assertFalse(self.v.posts)
        self.s.screen.get.assert_not_called()
        self.assertIn('Source: openai.com',str(self.c.channel.send.call_args_list))

    def test_routes(self):
        t=public_lookup.Topic()
        for q in ('Find the release date for Python 3.13','When did Python 3.13 come out?',
                  'Is there a Soundcore app for Mac?','And the one before that?'):
            t.words=q
            t.saved='When did Python 3.13 come out?'
            self.assertEqual(t.decide()[0],'public',q)
        for q in ('How about here?', 'Put both dates in this draft','Where did you get that?',
                  'What about my account?', 'What about the clipboard?'):
            t.words=q
            self.assertNotEqual(t.decide()[0],'public',q)


class AttentionTests(unittest.IsolatedAsyncioTestCase):
    def test_command_verbs_are_not_people_even_in_partial_captions(self):
        from intent import Attention
        for words in ('Circle Search in System Settings', 'Okay, circle Search',
                      'Click Search', 'Show Search', 'Open Search', 'Select Search',
                      'Highlight Send', 'Find Open', 'Please circle Search',
                      'Hey, circle Search', 'Hey, can you clear the circle?',
                      'Where did you get that?', 'Actually, clear it instead'):
            for split in range(1,len(words)):
                with self.subTest(words=words,split=split):
                    gate=Attention()
                    self.assertEqual(gate.hear(words[:split],0,False),words[:split])
                    self.assertEqual(gate.hear(words[split:],.3,False),words[split:])
                    self.assertFalse(gate.quiet)

    def test_side_conversation_does_not_require_a_name_on_every_later_turn(self):
        from intent import Attention
        for aside in ('Sam, circle Search', 'Hey Sam, open Search', 'Anna, highlight Send',
                      'Sarah, could you clear the circle?', 'Hey, can you pass me the salt?'):
            with self.subTest(aside=aside):
                gate=Attention()
                self.assertIsNone(gate.hear(aside,0,False))
                self.assertIsNone(gate.hear('Yes',2,False))
                self.assertIsNone(gate.hear('Send it',4,False))
                self.assertIsNone(gate.hear('Circle',6,False))
                self.assertEqual(gate.hear(' Search',6.3,False),'Circle Search')
                for n,words in enumerate(('Clear the circle','Try an arrow instead','End and mute')):
                    self.assertEqual(gate.hear(words,10+n*2,True),words)

    def test_split_greeting_to_someone_else_stays_quiet_until_clear_request(self):
        from intent import Attention
        gate=Attention()
        for n,delta in enumerate(('Hey',' An','na',', click',' Search')):
            gate.hear(delta,n*.2,False)
        self.assertTrue(gate.quiet)
        self.assertIsNone(gate.hear('Open it',3,False))
        self.assertEqual(gate.hear('Okay, circle Search',5,False),'Okay, circle Search')
        self.assertFalse(gate.quiet)

    async def test_claude_receives_direct_request_and_follow_up_without_wake_word(self):
        t=test_claude.Client()
        t.enterContext=self.enterContext
        t.addCleanup=self.addCleanup
        await t.asyncSetUp()
        t.api.return_value=answer('I can see the field.')
        for i,chunks in enumerate((('Circle',' Search in System Settings'),('Clear',' the circle'))):
            t.live_reply('Ready.')
            t.utterance(*chunks)
            self.assertFalse(t.c.attention.quiet)
            task=t.start('direct'+str(i))
            self.assertIsNotNone(task)
            await task
            self.assertEqual(t.latest(),''.join(chunks))
        self.assertEqual(t.api.await_count,2)
        self.assertFalse(t.f.v.posts)

    def test_silent_when_uncertain_and_recover_without_a_wake_word(self):
        from intent import Attention
        for words in ('Sarah, please open Safari', 'Hey Sam, search the web for tickets',
                      'Mum, are you coming?', 'Can you pass me the salt?',
                      'I wasn’t talking to you.', 'She said click send', 'Could you grab that?'):
            gate=Attention()
            with self.subTest(phrase=words):
                self.assertIsNone(gate.hear(words,0,False))
                self.assertIsNone(gate.hear('Yes',2,False))
                self.assertIsNone(gate.hear('Send it',4,False))
                self.assertEqual(gate.hear('Circle the search field',6,False),'Circle the search field')
                self.assertFalse(gate.quiet)

    async def test_ignored_delegation_cannot_act_later_or_change_goal(self):
        t=test_goal_context.Ownership()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)
        t.speech('Review the draft')
        t.delegate()
        await t.check('Review only. Leave unsent.')
        generation,turn=t.s.generation,t.s.input_turn
        t.event('session.output_transcript.delta',delta='Do you want to send that?')
        t.speech('Hey Sam,', ' can you send it?')
        t.delegate()
        self.assertTrue(t.c.attention.quiet)
        self.assertEqual((generation,turn),(t.s.generation,t.s.input_turn))
        self.assertNotIn('Sam',t.c.transcripts['input'])
        self.assertIn('unsent',t.s.goal.note)
        t.c.attention.at-=3
        t.speech('GlidePilot, show me the current draft.')
        self.assertFalse(t.c.attention.quiet)
        t.delegate()
        t.event('response.event',delegation_id='2',event=dict(type='response.output_item.done',
                item=dict(type='function_call',call_id='late',name='mac_control',
                          arguments=json.dumps(dict(actions=[click()])))))
        self.assertFalse(t.c.work)
        self.assertFalse(t.f.v.posts)

    async def test_silent_delegation_then_end_and_mute(self):
        t=test_claude.Client()
        t.enterContext=self.enterContext
        t.addCleanup=self.addCleanup
        await t.asyncSetUp()
        t.live_reply('What should I do?')
        t.utterance('Hey John, open Safari.')
        self.assertIsNone(t.start('side'))
        t.api.assert_not_awaited()
        t.c.attention.at-=3
        t.utterance('End',' and mute')
        t.c.check_voice_end(time.monotonic()+2)
        self.assertTrue(t.s.stop.is_set())
        t.api.assert_not_awaited()

    async def test_audio_held_only_during_aside(self):
        t=test_goal_context.Ownership()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.addCleanup(t.s.close)
        t.speech('Hey Anna, pass me the salt')
        t.s.output=Mock()
        class Track:
            i=0
            async def recv(self):
                self.i+=1
                if self.i==2:
                    t.c.attention.at-=3
                    t.speech('Computer, what time is it?')
                if self.i==3:t.s.stop.set()
                return self.i
        await t.c.drain(Track())
        t.s.output.assert_called_once_with(2)


class ResearchDraft(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=test_follow_through.Draft.asyncSetUp
    start=test_claude.Client.start
    hear=test_claude.Client.hear
    live_reply=test_claude.Client.live_reply

    async def test_sourced_facts_to_shorter_unsent_draft(self):
        import test_public_lookup
        self.s.research=public_lookup.Research(True)
        request=self.enterContext(patch.object(public_lookup,'request'))
        for i,(v,date) in enumerate([('3.13','October 7, 2024'),('3.12','October 2, 2023')]):
            result=test_public_lookup.fixture(url='https://python.org/releases')
            result['content'][1]['text']='Python '+v+' came out on '+date+'.'
            request.return_value=result
            self.hear(('When did Python 3.13 come out?' if not i else 'What about version 3.12?'))
            await self.start('research'+v)
            self.live_reply(result['content'][1]['text'])
        dates='October 7, 2024 and October 2, 2023'
        for i,(speech,expected) in enumerate([('Put both dates in this draft','The two release dates are '+dates),
                                             ('Shorter',dates),('Keep the dates',dates)]):
            self.s.last_input-=3
            self.hear(speech)
            self.api.side_effect=[
                tool('mac_control',dict(actions=[self.t.check,step('chat_draft','@1',expected)]),'edit'),
                self.finish]
            await self.start('draft'+str(i))
            self.assertEqual(self.t.map['composer']['AXValue'],expected)
            self.assertEqual(self.t.map['echo']['AXValue'],'')
            self.assertTrue(self.s.controls.chat.bound.verified)
            self.assertFalse(self.s.controls.chat.bound.attempted)
            self.assertFalse(self.s.research.check_draft(self.s.input_turn,'October 7, 2024',self.s.controls.chat.bound))
            self.live_reply('Verified the unsent draft.')
        self.t.ax.AXUIElementPerformAction.assert_not_called()
        self.assertEqual(request.await_count,2)


class Setup(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=test_claude.Client.asyncSetUp
    start=test_claude.Client.start
    hear=test_claude.Client.hear
    utterance=test_claude.Client.utterance
    live_reply=test_claude.Client.live_reply
    sent=test_claude.Client.sent
    async def test_setup(self):
        from pathlib import Path
        import tempfile
        import subprocess
        from PIL import ImageDraw
        folder=self.enterContext(tempfile.TemporaryDirectory())
        files=self.s.controls.files
        files.home=Path(folder).resolve()
        down=files.home/'Downloads'
        down.mkdir()
        name='Example'
        final=down/(name+'-code.dmg')
        part=down/(name+'-code.dmg.part')
        v=self.f.v
        state=[]
        def show(msg):
            state.append(msg)
            v.image.paste('white',(0,0,*v.image.size))
            ImageDraw.Draw(v.image).text((80,160),msg,font_size=36,fill='black')
        show('Download '+name+' Code')
        def post(q,event):
            v.posts.append(event)
            if len(v.posts)==3:show('Waiting for '+name+' Code')
            if len(v.posts)==6:show(name+' Code ready. Connect off.')
        self.f.d.q.CGEventPost.side_effect=post
        begin=time.monotonic()
        age=0
        delay=12.25
        fake=Mock(wraps=time)
        def tick():
            nonlocal age
            age+=.025
            if age>=delay+36.834:
                if part.exists():part.rename(final)
            elif age>=delay:
                with part.open('ab') as f:f.write(b'x')
            return begin+age
        fake.monotonic.side_effect=tick
        self.enterContext(patch('file_service.time',fake))
        self.enterContext(patch('file_service.POLL_SECONDS',.001))
        self.enterContext(patch('proactive_actions.unlocked',return_value=True))
        def open_file(cmd,**kwargs):
            assert cmd==['/usr/bin/open',str(final)],cmd
            show(name+' Code. Publish to all devices or leave off?')
            raise subprocess.TimeoutExpired(cmd,1)
        opened=self.enterContext(patch('file_service.subprocess.run',side_effect=open_file))
        def act(n,a):return tool('mac_control',dict(actions=[a]),n)
        self.api.side_effect=[act('download',click()),tool('mac_files',args('wait_download','Downloads',name),'transfer'),
                              tool('mac_files',args('open','F1'),'open'),act('check',step('observe','Screen')),
                              answer('Publish to all devices or leave off?')]
        self.utterance('Set up '+name+' Code.')
        await self.start()
        self.assertEqual(opened.call_count,1)
        self.assertEqual(len(v.posts),3)
        self.assertIn('Publish',self.sent()[-1]['content'])
        self.assertGreater(self.c.claude.passive_seconds,34)
        self.live_reply('Publish to all devices or leave off?')
        self.utterance('Leave it',' off.')
        self.api.side_effect=[act('off',click(320)),act('read',step('observe','Screen')),
                              act('finish',step('finish_task',text=name+' Code ready. Connect off.'))]
        await self.start('specific')
        self.assertEqual(state[-1],name+' Code ready. Connect off.')
        self.assertEqual(len(v.posts),6)
        self.assertIn(state[-1],self.sent()[-1]['content'])
        self.assertEqual(opened.call_count,1)
