"""Replay the public search, name correction and interrupted follow-up on build 111."""
import asyncio
import io
import json
import time
import unittest
import wave
from unittest.mock import AsyncMock, Mock, patch

import goal_context
import live_cost
import public_lookup as web
import search_speech as speech
import test_public_lookup

ORIGINAL='Search the web for the release date of Titan 3.13'
CORRECT='Search the web for the release date of Python 3.13'
NEXT='Search the web for the release date of Python 3.12'
PACKET=b'\x01\x02'*960


class TestSearchSpeech(unittest.TestCase):
    def test_conservative_substitution(self):
        self.assertEqual(speech.refined(ORIGINAL,CORRECT+'.0.'),CORRECT)
        self.assertEqual(speech.refined(ORIGINAL,ORIGINAL),ORIGINAL)
        self.assertEqual(speech.refined('Look up the release date of Roomy 4.0',
                                      'Look up the release date of Ruby 4.0'),
                         'Look up the release date of Ruby 4.0')
        for alt in [NEXT,'Click Send',CORRECT+' and buy it', 'Open Safari', None,
                    CORRECT.replace('Python','my password'),CORRECT.replace('Python','important')]:
            self.assertEqual(speech.refined(ORIGINAL,alt),ORIGINAL)
        self.assertEqual(speech.refined(CORRECT,CORRECT.replace('Python','Swift')),CORRECT)

    def test_mute_and_bound(self):
        c=speech.Clip()
        for i in range(800):
            c.feed(i/50,PACKET,5,False)
        self.assertEqual(len(c.frames),600)
        self.assertIsNone(c.take(5,16,6))
        for i in range(50):
            c.feed(i/50,PACKET,7,False)
        c.feed(1,PACKET,8,True)
        self.assertFalse(c.frames)
        for i in range(800):
            c.feed(i/50,PACKET,9,False)
        data,ms=c.take(4,16,9)
        self.assertEqual(ms,12000)
        with wave.open(io.BytesIO(data)) as f:
            self.assertEqual((f.getframerate(),f.getnchannels(),f.getnframes()),(48000,1,12*48000))
        self.assertFalse(c.frames)
        self.assertIsNone(web.Research(True).clip)
        self.assertIsNone(web.Research(False,True).clip)

    def test_no_stale_or_unrelated_lookup(self):
        for command in ['Open Safari', 'Open Python', 'Click the search box', 'Type Python',
                        'Send Python', 'End and mute', 'Search this screen','My calendar',
                        'Show me where it is','Circle Python','Stop','Cancel','Python@example.org']:
            topic=web.Topic()
            topic.hear(1,CORRECT,1)
            topic.remember(CORRECT)
            topic.hear(2,command,2)
            self.assertNotEqual(topic.decide()[0],'public',command)
        topic.hear(3,'Python',310)
        self.assertFalse(topic.decide()[0])

    def test_pause_at_different_word_boundaries(self):
        for point in ('web','for','release','date','of','Python'):
            t=web.Topic()
            idx=CORRECT.index(point)+len(point)
            t.hear(1,CORRECT[:idx],1)
            t.hear(2,CORRECT[idx:],3)
            self.assertEqual(t.decide(),('public',CORRECT),point)

    def test_correction_and_context(self):
        t=web.Topic()
        t.hear(1,ORIGINAL,1)
        t.remember(ORIGINAL)
        for command in ('Python','No, Python!','I meant Python, the programming language.',
                        'Actually, Python','Python, not Titan.'):
            t.hear(command,command,6)
            self.assertEqual(t.decide(),('public',CORRECT))
        t.remember(CORRECT)
        for words in ('How about 3.12?', '3.12', 'And 3.12','What about Python 3.12?'):
            t.hear(words,words,11)
            self.assertEqual(t.decide(),('public',NEXT))
        t.hear(9,'What about my account?',42)
        self.assertEqual(t.decide(),('personal',''))

    def test_cost(self):
        e=live_cost.Estimate(Mock())
        e.speech_check(12000)
        self.assertAlmostEqual(e.units/20_000_000,.0009)


class Replay(unittest.IsolatedAsyncioTestCase):
    setUp=test_public_lookup.Integration.setUp
    connect=test_public_lookup.Integration.connect
    hear=test_public_lookup.Integration.hear
    start=test_public_lookup.Integration.start

    def setup_control(self,check=False):
        self.s.actions=True
        self.s.goal=goal_context.Goal()
        self.s.research=web.Research(True,check)
        self.s.mic.mute_epoch=0
        self.s.mic.muted=False
        self.enterContext(patch('claude_worker.client',side_effect=AssertionError('Unexpected desktop worker')))

    def feed(self):
        now=time.monotonic()
        for i in range(50):
            self.s.research.clip.feed(now-1+i/50,PACKET,0,False)

    def reply(self,text):
        self.c.message(json.dumps(dict(type='session.output_transcript.delta',delta=text)))

    async def test_real_sequence_with_interleaved_audio(self):
        self.setup_control()
        await self.connect()
        self.hear(ORIGINAL)
        await self.start()
        self.reply('Which product?')
        self.hear(' Python ')
        await self.start(name='correction')
        self.reply('Python 3.13')
        self.hear(' How')
        self.reply('.0')
        self.hear(' about')
        self.reply('—')
        self.hear(' 3.12 ')
        await self.start(name='follow')
        self.assertEqual([c.args[0] for c in self.request.await_args_list],[ORIGINAL,CORRECT,NEXT])
        self.assertEqual(self.s.calls,set())
        self.s.screen.get.assert_not_called()
        self.assertFalse(self.v.posts)

    async def test_ai_check_then_claude_public_only(self):
        self.setup_control(True)
        await self.connect()
        self.feed()
        self.hear(ORIGINAL)
        with patch.object(speech,'transcribe',new_callable=AsyncMock,return_value=CORRECT) as api:
            await self.start()
        self.assertEqual(api.await_count,1)
        self.assertEqual(api.await_args.args[1],'open-test')
        self.assertEqual(self.request.await_args.args[0],CORRECT)
        self.assertEqual(self.request.await_args.args[2],self.s.claude_key)
        self.assertEqual(self.s.research.topic.saved,CORRECT)
        self.s.screen.get.assert_not_called()

    async def test_unavailable_transcription_uses_live_words(self):
        self.setup_control(True)
        await self.connect()
        self.feed()
        self.hear(CORRECT)
        with patch.object(speech,'transcribe',side_effect=TimeoutError):
            await self.start()
        self.assertEqual(self.request.await_args.args[0],CORRECT)
        self.s.screen.get.assert_not_called()

    async def test_interrupted_during_second_listen(self):
        self.setup_control(True)
        await self.connect()
        self.feed()
        self.hear(ORIGINAL)
        started=asyncio.Event()
        async def block(*a):
            started.set()
            await asyncio.Event().wait()
        with patch.object(speech,'transcribe',side_effect=block):
            task=self.start()
            await asyncio.wait_for(started.wait(),3)
            self.c.stop.set()
            await asyncio.wait_for(task,1)
        self.request.assert_not_called()
        self.s.screen.get.assert_not_called()

    async def test_private_question_never_retranscribed(self):
        self.setup_control(True)
        await self.connect()
        self.feed()
        self.hear('Search online for my password in Python 3.13')
        with patch.object(speech,'transcribe',new_callable=AsyncMock) as api:
            await self.start()
        api.assert_not_called()
        self.request.assert_not_called()
        self.s.screen.get.assert_not_called()

    async def test_openai_misdirected_desktop_tool_on_followup(self):
        self.setup_control()
        await self.connect(False)
        self.request.return_value=test_public_lookup.fixture(False)
        self.s.research.topic.remember(CORRECT)
        self.s.research.topic.saved_at=time.monotonic()
        self.hear('How about 3.12?')
        self.start(False)
        self.v.enqueue('open_url',text='https://example.org')
        await asyncio.gather(*self.c.work)
        self.assertEqual(self.request.await_args.args[0],NEXT)
        self.s.screen.get.assert_not_called()
        self.assertFalse(self.v.posts)

    async def test_speech_wire_uses_only_openai_audio(self):
        import httpx2
        client=httpx2.AsyncClient
        async def receive(request):
            body=await request.aread()
            self.assertEqual(str(request.url),'https://api.openai.com/v1/audio/transcriptions')
            self.assertEqual(request.headers['Authorization'],'Bearer test-key')
            for part in [b'keywords[]',b'languages[]',b'gpt-transcribe',b'test-clip',b'audio/wav']:
                self.assertIn(part,body)
            self.assertNotIn(b'screenshot',body)
            return httpx2.Response(200,json={'text':CORRECT})
        def factory(**kw):
            self.assertFalse(kw['trust_env'])
            self.assertFalse(kw['follow_redirects'])
            return client(transport=httpx2.MockTransport(receive),**kw)
        with patch.object(httpx2,'AsyncClient',factory):
            self.assertEqual(await speech.transcribe(b'test-clip','test-key',True),CORRECT)

    async def test_search_disabled_no_browser_or_extra_transcription(self):
        self.setup_control()
        self.s.research=web.Research(False,True)
        await self.connect()
        self.hear(CORRECT)
        await self.start()
        self.request.assert_not_called()
        self.s.screen.get.assert_not_called()
        self.assertIn(web.OFF,str(self.c.channel.send.call_args_list))
