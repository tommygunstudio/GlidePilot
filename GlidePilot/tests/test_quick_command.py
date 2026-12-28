"""Build 101. Both clients, private microphone and a fake dual-display Mac."""
import asyncio
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock, AsyncMock

import action_models
import action_provider
import claude_worker
import command_shortcut
import quick_command as q
import test_claude
import test_visual_loop


class Commands(unittest.TestCase):
    def test_navigation(self):
        self.assertEqual(q.route('Open Safari.')[0],'navigate')
        self.assertEqual(q.route('Please scroll down!')[0],'navigate')
        for phrase in ('Open Safari?', 'Do not scroll down', 'Open Safari then click', 'Explain this'):
            self.assertEqual(q.route(phrase)[0], 'ask')

    def test_reminder(self):
        self.assertEqual(q.route('Remind me in ten minutes to stretch')[1]['op'], 'create')
        self.assertEqual(q.route('Show my goals')[1]['op'], 'list')
        self.assertEqual(q.route('confirm goal')[1]['op'], 'confirm')
        self.assertEqual(q.route('Clear annotations')[0], 'clear')
        self.assertEqual(q.route('stop')[0], 'stop')

    def test_shortcut_choice(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(command_shortcut,'FILE',Path(folder)/'test'):
            self.assertEqual(command_shortcut.read(), command_shortcut.DEFAULT)
            command_shortcut.save('Off')
            self.assertEqual(command_shortcut.read(),'Off')

    def test_no_secure_text(self):
        driver = Mock()
        driver.ax.AXUIElementCopyAttributeValue.side_effect = [(0,'input'),(0,'AXSecureTextField')]
        self.assertEqual(q.selection(driver,7),'')
        self.assertEqual(driver.ax.AXUIElementCopyAttributeValue.call_count,2)

    def test_display_edges(self):
        from command_panel import position
        self.assertEqual(position((-10,800),(-1000,20,1000,780)),(-568,560))
        self.assertEqual(position((1,-30),(0,-800,1250,800)),(19,-240))

    @patch('quick_command.proactive_actions.unlocked',return_value=True)
    @patch('urllib.request.build_opener')
    def test_audio_only(self,build,_):
        stop = threading.Event()
        api = build.return_value
        api.open.return_value=io.BytesIO(b'{"text":"Open Notes"}')
        self.assertEqual(q.transcribe('fake','English',bytes(49000),stop),'Open Notes')
        req=api.open.call_args.args[0]
        self.assertTrue(req.full_url.endswith('/audio/transcriptions'))
        self.assertIn(b'RIFF',req.data)
        self.assertIn(b'gpt-4o-mini-transcribe',req.data)
        self.assertIn(b'name="language"\r\n\r\nen',req.data)
        self.assertNotIn(b'image',req.data)
        stop.set()
        with self.assertRaises(q.Problem):
            q.transcribe('fake','English',bytes(50000),stop)
        api.open.assert_called_once()

    @patch('quick_command.proactive_actions.unlocked',return_value=True)
    @patch('live_desktop.Mic')
    def test_released_before_ready(self,mic,_):
        release=threading.Event()
        release.set()
        with patch.object(q,'transcribe') as send, self.assertRaises(q.Problem):
            q.speech(None,'fake','English',threading.Event(),release,Mock())
        send.assert_not_called()
        mic.return_value.close.assert_called_once()


class OneShot(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        v=self.v=test_visual_loop.Visual()
        v.setUp()
        self.addCleanup(v.s.close)
        self.enterContext(patch('quick_command.proactive_actions.unlocked',return_value=True))
        self.enterContext(patch('live_desktop.DesktopCapture',return_value=v.s.screen))
        self.api=self.enterContext(patch('providers.post_json'))
        self.enterContext(patch.object(claude_worker,'client',return_value=AsyncMock()))
        self.anthropic=self.enterContext(patch.object(claude_worker,'complete',new_callable=AsyncMock))
        self.stop=threading.Event()
        self.marks=[]
        self.anchor=(100,None)
        v.d.workspace.frontmostApplication.return_value.processIdentifier.return_value=100

    async def request(self,claude=False,control=False):
        settings=dict(claude=claude,key=test_claude.KEY if claude else 'fake',
            app='Canvas',model=action_provider.SONNET if claude else action_models.AUTO,
            language='English')
        def report(k,v):
            if k=='annotation':
                self.marks.append(v.mark)
                v.receipt.set_result('Verified annotation shown.')
        return await asyncio.wait_for(q.run_ai(self.v.d,self.anchor,(-500,400),control,'show me',
            [dict(request='find Save',result='on left')],object(),settings,self.stop,report),5)

    async def test_claude(self):
        self.anthropic.side_effect = [
            test_claude.tool('mac_guidance',dict(kind='show_arrow', x=250,y=500,text='Save')),
            test_claude.answer('Here')]
        self.assertEqual(await self.request(True),'Here')
        self.assertEqual(len(self.marks),1)
        self.api.assert_not_called()
        self.assertFalse(self.v.posts)

    async def test_openai(self):
        self.api.side_effect = [
            dict(status='completed',output=[dict(type='function_call',name='mac_guidance',call_id='1',
                arguments=json.dumps(dict(kind='show_arrow',x=250,y=500,text='Save')))]),
            dict(status='completed',output=[dict(type='message',content=[dict(type='output_text',text='Here')])])]
        self.assertEqual(await self.request(),'Here')
        payload=self.api.call_args.args[1]
        self.assertEqual([t['name'] for t in payload['tools']],['mac_guidance'])
        self.assertIn('find Save',str(payload['input'][0]))
        self.assertIn('[250, 500]',str(payload['input'][0]))
        self.assertFalse(payload['store'])
        self.assertEqual(len(self.marks),1)
        self.anthropic.assert_not_called()
        self.assertFalse(self.v.posts)

    async def test_control(self):
        self.anchor=q.focus(self.v.d,True)
        self.api.return_value=dict(status='completed',output=[dict(type='message',content=[
            dict(type='output_text',text='Need a target')])])
        self.assertEqual(await self.request(control=True),'Need a target')
        self.assertIn('mac_control',[t['name'] for t in self.api.call_args.args[1]['tools']])

    async def test_control_rejected_in_guide(self):
        self.api.return_value=dict(status='completed',output=[dict(
            type='function_call',name='mac_control',call_id='9',arguments='{}')])
        with self.assertRaises(q.Problem):
            await self.request()
        self.assertFalse(self.v.posts)

    async def test_focus_changed(self):
        self.anchor=(112,None)
        with self.assertRaises(q.Problem):
            await self.request()
        self.api.assert_not_called()

    async def test_cancel(self):
        self.stop.set()
        with self.assertRaises(q.Problem):
            await self.request()
        self.api.assert_not_called()
