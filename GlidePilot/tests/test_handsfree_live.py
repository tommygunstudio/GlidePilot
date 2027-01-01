"""Offline Mac UI and provider fixtures only. No Azure requests or desktop input."""
import sys
import threading
import unittest
from unittest.mock import Mock, patch

import live_permissions as lp
import test_accessible_controls
import test_review_consent as consent
import test_voice_actions as voice
from test_action_sequence import click
from window_recording import Review

DOC = 'https://portal.azure.com/#create/Microsoft.VirtualMachine'


class Portal(unittest.IsolatedAsyncioTestCase):
    setUp = consent.Consent.setUp
    request = consent.Consent.request
    tool = consent.Consent.tool
    ask = voice.VoiceActions.ask
    reply = voice.VoiceActions.reply

    async def asyncSetUp(self):
        await consent.Consent.asyncSetUp(self)
        self.field.update(AXTitle='Create', AXValue=None)
        self.page = {'AXDocument':DOC, 'AXTitle':'Create a virtual machine | Microsoft Azure'}
        ax = self.s.driver.ax.AXUIElementCopyAttributeValue
        read = ax.side_effect
        def attr(el, key, out):
            if key == 'AXFocusedWindow':
                return 0, 'portal'
            if el == 'portal':
                return 0, self.page.get(key)
            return read(el, key, out)
        ax.side_effect = attr
        self.s.review_check = Mock(return_value='pay')

    async def test_review_is_navigation_even_with_erroneous_model_hint(self):
        self.field.update(AXTitle='Review + create')
        self.s.declaration = dict(effect='pay')
        with patch.object(lp,'request') as prompt:
            for role in ('AXButton','AXRadioButton'):
                self.field.update(AXRole=role)
                self.assertTrue(lp.permit(self.s,click(),lambda: True))
        prompt.assert_not_called()
        self.s.review_check.assert_not_called()

    async def test_metered_not_fixed_checkout_and_only_one_click(self):
        review = await self.ask(click(),'Yes',effect='pay')
        self.assertIn('Usage charges',review.question)
        await self.reply('Yes')
        await self.reply('Yes')
        self.assertEqual(len(self.t.f.v.posts),3)
        self.s.review_check.assert_not_called()

    async def test_safari_web_area_fallback_rechecks_document(self):
        self.page.pop('AXDocument')
        with patch('safari_window.ax_url',return_value=[DOC]) as urls:
            await self.ask(click(),'Yes',effect='pay')
            urls.return_value=[DOC+'/different']
            await self.reply('Yes')
            self.assertFalse(self.t.f.v.posts)

    async def test_create_declined(self):
        await self.ask(click(),'No',effect='routine')
        await self.tool(lp.ANSWER,dict(allow=False,reply='No'))
        self.assertFalse(self.t.f.v.posts)

    async def test_changed_document_after_question(self):
        await self.ask(click(),'Yes',effect='commit')
        self.page['AXDocument'] += '/other'
        await self.reply('Yes')
        self.assertFalse(self.t.f.v.posts)

    async def test_other_pages_and_real_payments_keep_amount_check(self):
        self.s.declaration = dict(effect='pay')
        with patch.object(lp,'request') as prompt:
            for url,name in [('https://portal.azure.com.example/', 'Create'),
                             ('https://portal.azure.com@other.example/', 'Create'),
                             (DOC,'Pay now'),(DOC,'Place order'),('', 'Create')]:
                self.page['AXDocument']=url
                self.field['AXTitle']=name
                self.assertFalse(lp.permit(self.s,click(),lambda:True))
                self.assertIn('GlidePilot',self.s.review_problem)
        prompt.assert_not_called()


class Labels(unittest.TestCase):
    def test_resolve_portal_button_but_keep_genuine_ambiguity(self):
        w = test_accessible_controls.Web()
        w.setUp()
        label = 'Review + create'
        w.entry('advance','AXButton',label,-650,430)
        w.entry('tab','AXRadioButton',label,-500,140)
        def attr(el,key,out):
            if el==('win',21) and key=='AXDocument':
                return 0,DOC
            return w.attr(el,key,out)
        w.ax.AXUIElementCopyAttributeValue.side_effect=attr
        w.step('activate_control',label)
        self.assertEqual(w.ops,['advance'])
        w.nodes['tab']['AXRole']='AXButton'
        w.step('activate_control',label)
        self.assertEqual(w.ops,['advance'])


@unittest.skipUnless(sys.platform=='darwin','Mac Live controls')
class VoiceUI(unittest.TestCase):
    def setUp(self):
        from stream_panel import StreamPanel
        self.p = p = StreamPanel.__new__(StreamPanel)
        p.review=p.consent_panel=p.demo=None
        p.stop=threading.Event()
        p.win=p.source=Mock()
        p.source.mic.muted=False
        p.command=False
        p.live=p.page=object()
        p.overlay_only=lambda:True
        p.spoken=Mock()
        p.spoken.get.return_value=True
        p.action=Mock()
        self.q=Review('live_action','detail')
        self.q.voice=True
        self.q.question='Create this resource?'
        self.q.shown=None

    def test_no_modal_no_ui_grant_or_activation(self):
        with patch('menu_bar.ConsentPanel') as panel:
            self.p.show_review(self.q)
            panel.assert_not_called()
        self.assertTrue(self.q.shown)
        self.assertFalse(self.q.done.is_set())
        self.p.action={'text': 'other'}
        self.p.answer_review(True)
        self.assertFalse(self.q.accepted)
        self.assertIsNone(self.p.review)
        self.p.win.lift.assert_not_called()

    def test_fallback_when_voice_not_available(self):
        for one,mute,speak in [(True,False,True),(False,True,True),(False,False,False)]:
            self.setUp()
            self.p.command=one
            self.p.source.mic.muted=mute
            self.p.spoken.get.return_value=speak
            with patch('menu_bar.ConsentPanel') as panel:
                panel.return_value.poll.return_value=None
                self.p.show_review(self.q)
                panel.assert_called_once()
                self.p.answer_review(False)
            self.assertFalse(self.q.accepted)

    def test_bar_question_clears_and_mute_end_remain_available(self):
        import menu_bar
        state=Mock(agent=None,stop=self.p.stop,testing=False,command=False,source=self.p.source,
                   local=False,live_status='Listening',clip_name=None,fees={'text':''})
        state.actions.get.return_value=True
        with patch('menu_bar.ConsentPanel') as panel:
            self.p.show_review(self.q)
            panel.assert_not_called()
        state.review=self.q
        bar=menu_bar.state(state)
        self.assertEqual(bar.question,self.q.question)
        self.assertEqual((bar.primary,bar.mic),('End & mute','Mute mic'))
        state.review=None
        self.assertEqual(menu_bar.state(state).question,'')
