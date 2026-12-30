import asyncio,json,threading,unittest
from unittest.mock import AsyncMock,Mock,call,patch
from aiortc import RTCPeerConnection,RTCConfiguration,RTCSessionDescription
from live_api import Call,LiveError,exchange
from live_probe import Probe

class Loopback(unittest.IsolatedAsyncioTestCase):
    async def test_both_tracks(self):
        await self.loopback(6)

    async def test_unlimited_local_stop(self):
        await self.loopback(None)

    async def test_spoken_end_with_live_media_and_no_delegation(self):
        await self.loopback(7,spoken=True)

    async def test_spoken_end_after_long_transcript(self):
        await self.loopback(9,spoken=True,long_request=True)

    async def loopback(self,limit,spoken=False,long_request=False):
        loop=asyncio.get_running_loop()
        other=RTCPeerConnection(RTCConfiguration(iceServers=[]))
        stop=threading.Event()
        received={'video':0,'audio':0}
        tasks=[]
        channel=None
        @other.on('datachannel')
        def connected(dc):
            nonlocal channel
            channel=dc
            self.assertEqual(dc.label,'oai-events')
            @dc.on('message')
            def event(raw):
                if json.loads(raw)['type']=='session.close':
                    dc.send(json.dumps({'type':'session.closed'}))
            dc.send(json.dumps({'type':'session.started'}))
        async def consume(track):
            while not stop.is_set():
                frame=await track.recv()
                if track.kind=='video': self.assertEqual(frame.width,960)
                received[track.kind]+=1
                if received['video']>=3 and received['audio']>=14:
                    if not spoken:
                        stop.set()
                    elif channel and not sent.is_set():
                        sent.set()
                        if long_request:
                            channel.send(json.dumps(dict(type='session.input_transcript.delta',
                                                         delta='Describe the layout in detail. '*20)))
                            await asyncio.sleep(1.5)  # Normal pause, shorter than a hard reset.
                        for delta in (' End',' and',' mute'):
                            channel.send(json.dumps(dict(type='session.input_transcript.delta',delta=delta)))
                        channel.send(json.dumps(dict(type='session.output_transcript.delta',delta="I can't end sharing.")))
        @other.on('track')
        def track(t): tasks.append(asyncio.create_task(consume(t)))
        async def answer(sdp):
            await other.setRemoteDescription(RTCSessionDescription(sdp=sdp,type='offer'))
            await other.setLocalDescription(await other.createAnswer())
            return other.localDescription.sdp
        def offer(key,session,sdp):
            self.assertEqual(session['model'],'gpt-live-1.2')
            self.assertIn('H264',sdp)
            self.assertIn('opus',sdp)
            return asyncio.run_coroutine_threadsafe(answer(sdp),loop).result(timeout=5)
        sent=asyncio.Event()
        source=Probe()
        report=Mock()
        if spoken:
            from live_desktop import DesktopSource
            # Use real track transport, synthetic media and no physical devices.
            desktop=DesktopSource(Mock(),3,None,False,report,stop)
            desktop.picture,desktop.pcm=source.picture,source.pcm
            desktop.tick=AsyncMock()
            stream=desktop.mic.stream=Mock(closed=False)
            stream.close.side_effect=lambda **kw:setattr(stream,'closed',True)
            source=desktop
        c=Call(source,stop,report,limit=limit)
        try:
            await asyncio.wait_for(c.run('test',offer=offer), timeout=15)
            self.assertTrue(c.ready and c.closed)
            if spoken:
                self.assertTrue(sent.is_set() and stream.closed and source.closed)
                self.assertEqual(c.transcripts['output'],'')
                self.assertFalse(c.seen_delegations)
                events=report.call_args_list
                self.assertLess(events.index(call('ending',True)),events.index(call('shutdown',True)))
                self.assertEqual(events.count(call('shutdown',True)),1)
            self.assertGreaterEqual(received['video'],3)
            self.assertGreaterEqual(received['audio'],14)
        finally:
            for task in tasks: task.cancel()
            await other.close()
    def test_empty_key(self):
        with self.assertRaises(LiveError): exchange('',{},'')
    def test_no_key_leak(self):
        import urllib.error,io
        err=urllib.error.HTTPError('url',401,'sensitive',{},io.BytesIO(b'{"error":{"message":"sensitive","code":"invalid_api_key"}}'))
        with patch('urllib.request.build_opener') as factory:
            factory.return_value.open.side_effect=err
            with self.assertRaises(LiveError) as caught: exchange('sensitive',{},'')
        self.assertNotIn('sensitive',str(caught.exception))
        self.assertIn('401',str(caught.exception))
