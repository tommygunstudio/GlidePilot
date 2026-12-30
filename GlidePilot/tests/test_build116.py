"""Regression checks using simulated turns and actions, without network or Mac input."""
import asyncio
import json
import time
import unittest
from pathlib import Path

import intent
import test_claude
import test_model_live
import test_review_consent
import test_voice_end
from model_eval import replay


class Search(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=test_review_consent.Search.asyncSetUp
    report=test_review_consent.Search.report
    hear=test_review_consent.Search.hear
    ask=test_review_consent.Search.ask

    async def test_public_followups(self):
        for prior,topic,question in [
            ('I’m following the Arsenal game today.','Arsenal','Who won the match today?'),
            ('Look up Anna Kendrick.','Anna Kendrick','Any news about Anna?'),
            ('Going up the Space Needle today.','Space Needle','What time do they close tonight?'),
            ('Tell me about the Central line.','Central line','Is it running normally right now?'),
            ('Check New Zealand versus Australia.','New Zealand versus Australia','Who won?'),
            ('Compare the euro with the Canadian dollar.','euro with the Canadian dollar',"What's the rate now?"),
            ('We are visiting Tromsø.','Tromsø','Will it be cloudy?'),
            ('Look up the Boston Marathon.','Boston Marathon','What day is it on?')]:
            self.hear(prior)
            self.lookup.topic.handled_request(self.s.input_turn)
            self.hear(question)
            query=topic+' '+question.rstrip('?')
            await self.ask(query)
            self.provider.assert_awaited_once_with(query,replay.web.TERRA,'fake')
            self.provider.reset_mock()
        self.assertFalse(self.prompts)

    async def test_no_splicing_or_untrusted_topic(self):
        self.hear('Compare Python 3.12.4 to Ruby.')
        t=self.lookup.topic
        t.handled_request(1)
        self.hear('Sam, where is Barnaby?')
        self.hear('When was it released?')
        for topic in ['Python 3.12','12.4','Ruby Python','Python Ruby','Barnaby','Outlook']:
            self.assertFalse(t.spoken(topic+' When was it released?'),topic)
        self.assertFalse(t.spoken('Ruby released'))
        self.assertTrue(t.spoken('Python 3.12.4 When was it released?'))
        self.assertFalse(t.spoken('Python 3.12'))
        await self.ask('Barnaby When was it released?')
        self.assertEqual(len(self.prompts),1)
        self.provider.assert_not_awaited()

    async def test_expired_or_sensitive_context(self):
        t=self.lookup.topic
        t.hear(1,'Look up London',time.monotonic()-301)
        t.handled_request(1)
        t.hear(2,'My password is rose',time.monotonic())
        t.handled_request(2)
        t.hear(3,'When?',time.monotonic())
        self.assertFalse(t.spoken('London When?'))
        self.assertFalse(t.spoken('rose When?'))
        self.assertFalse(t.spoken('rose'))


class Speech(unittest.IsolatedAsyncioTestCase):
    setUp=test_voice_end.VoiceEndTests.setUp
    hear=test_voice_end.VoiceEndTests.hear

    async def test_disconnect_during_busy_action(self):
        async with self.s.action_lock:
            self.hear('Please disconnect',' the voice',' assistant now.')
            self.c.check_voice_end(time.monotonic()+2)
            self.assertTrue(self.c.stop.is_set() and self.s.cancel.is_set())
            self.assertFalse(self.v.posts)

    def test_not_a_shutdown(self):
        for words in ['Disconnect Bluetooth','Disconnect the call','Please disconnect the voice assistant now and then reconnect',
                      'Type disconnect the voice assistant','Do not disconnect GlidePilot','He said disconnect the voice assistant']:
            self.assertFalse(intent.end_sharing(words))


class Dictation(unittest.IsolatedAsyncioTestCase):
    setUp=test_model_live.ModelSearch.setUp
    connect=test_model_live.ModelSearch.connect
    hear=test_model_live.ModelSearch.hear
    start=test_model_live.ModelSearch.start
    send=test_model_live.ModelSearch.send

    async def check_skip(self,claude):
        await self.connect(claude)
        self.hear('That will be all for now, goodbye and best wishes.')
        if claude:
            self.model.side_effect=[test_claude.tool('ignore_turn',{})]
            await self.start()
        else:
            self.start(False)
            self.send('ignore_turn',{})
            await asyncio.gather(*list(self.c.work))
        self.assertFalse(self.v.posts)
        self.request.assert_not_awaited()
        self.assertFalse(self.c.stop.is_set())
        self.assertTrue(self.c.aside)
        self.assertEqual(self.s.finished_turn,self.s.input_turn)
        self.assertFalse(any(json.loads(a.args[0])['type']=='session.commentary.append'
                             for a in self.c.channel.send.call_args_list))
        self.s.last_input=time.monotonic()-4
        self.hear('Search for lunar eclipse dates')
        self.assertFalse(self.c.aside)
        self.assertFalse(self.s.research.topic.spoken('best wishes'))
        if claude:
            self.assertNotIn('best wishes',str(self.c.claude.history))
        if claude:
            self.model.side_effect=[test_claude.tool('public_lookup',dict(query='lunar eclipse dates'))]
            await self.start(name='next')
        else:
            self.start(False,name='next')
            for _ in range(2):
                self.send('public_lookup',dict(query='lunar eclipse dates'))
                await asyncio.gather(*list(self.c.work))
        self.request.assert_awaited_once()

    async def test_sonnet_skip(self):
        await self.check_skip(True)

    async def test_responses_skip(self):
        await self.check_skip(False)


class Recovery(unittest.IsolatedAsyncioTestCase):
    async def test_repeat_requires_original_empty_field(self):
        path=Path(__file__).parent/'model_eval'/'situations-v2.jsonl'
        case=next(c for c in map(json.loads,path.read_text().splitlines()) if c['id']==63)
        for sample,want in [(case,'type'),(dict(case,screen=['Subject: Bud'],fresh_value='Bud'),'blocked'),
                            (dict(case,screen=[],interrupted_field='other',fresh_value=''),'blocked')]:
            got=await replay.dispatch(sample,'candidate','mac_simulator',dict(event='type',repeat=True))
            self.assertEqual(got[0],want)
