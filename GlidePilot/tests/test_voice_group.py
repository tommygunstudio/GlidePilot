import asyncio,time,unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import test_review_consent as rc
import test_files, file_service,live_permissions as lp
class VoiceBatch(unittest.IsolatedAsyncioTestCase):
    setUp=rc.Consent.setUp
    asyncSetUp=rc.Consent.asyncSetUp
    request=rc.Consent.request
    tool=rc.Consent.tool
    async def test_confirm(self):
        s=self.s
        ready=asyncio.Event()
        loop=asyncio.get_running_loop()
        shown=[]
        def report(k,v):
            if k=='local_review':
                shown.append(v.target)
                v.shown=time.monotonic()
                loop.call_soon_threadsafe(ready.set)
        s.review_check=lambda task,data:'allow' if task=='reply' and data['reply']=='Yes' else 'deny'
        with tempfile.TemporaryDirectory() as temp,patch.object(s,'report',side_effect=report):
            root=Path(temp).resolve()
            dest=root/'moved'
            dest.mkdir()
            items=[root/'blue.txt',root/'red.txt']
            refs=[]
            for p in items:
                p.write_text('synthetic')
                refs.append(s.controls.files.record(file_service.Item.capture(p))['ref'])
            with patch.object(file_service,'native_trash',side_effect=lambda p:p.rename(dest/p.name)) as move:
                request=asyncio.create_task(self.tool('mac_files',dict(test_files.args('trash',','.join(refs)),effect='delete',commitment_text='',commitment_target='',authorization='')))
                await asyncio.wait_for(ready.wait(),3)
                self.t.speech('Yes')
                await request
                move.assert_not_called()
                self.assertEqual(len(shown),1)
                self.assertTrue(all(str(p) in shown[0] for p in items))
                self.t.delegate()
                self.s.last_input-=1
                await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
                self.assertEqual(move.call_count,2)
                self.assertTrue(all((dest/p.name).is_file() for p in items))
                await self.tool(lp.ANSWER,dict(allow=True,reply='Yes'))
                self.assertEqual(move.call_count,2)
