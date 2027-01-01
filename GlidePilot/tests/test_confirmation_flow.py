"""Use synthetic AX, speech and dispatch. Never interact with a real tenant."""
from dataclasses import replace
import unittest
from unittest.mock import patch
import live_permissions as lp
import live_confirmation as flow
import test_voice_actions as voice
import test_review_consent as consent
from test_action_sequence import click, step

DOC='https://portal.azure.com/#@test/resource/subscriptions/123-ab/resourceGroups/practice/overview'


class Confirmation(unittest.IsolatedAsyncioTestCase):
    setUp=consent.Consent.setUp
    request=consent.Consent.request
    tool=consent.Consent.tool
    ask=voice.VoiceActions.ask
    reply=voice.VoiceActions.reply

    async def asyncSetUp(self):
        await consent.Consent.asyncSetUp(self)
        self.field.update(AXWindow='window',AXTitle='Delete resource group',AXValue=None)
        self.page={'AXDocument':DOC,'AXTitle':'practice - Microsoft Azure'}
        self.panel={'AXSubrole':'AXDialog','AXTitle':'Delete resource group practice?'}
        ax=self.s.driver.ax.AXUIElementCopyAttributeValue
        read=ax.side_effect
        def attr(el,key,out):
            if key=='AXFocusedWindow':return 0,'window'
            if el=='window':return 0,self.page.get(key)
            if el in ('sheet','final'):return 0,self.panel.get(key)
            if el=='option' and key=='AXRole':return 0,'AXCheckBox'
            return read(el,key,out)
        ax.side_effect=attr
        self.s.review_check=lambda *a:'delete'

    async def begin(self):
        review=await self.ask(click(),'Yes',effect='delete')
        self.assertIn('resource group practice',review.question)
        await self.reply('Yes')
        self.assertEqual(len(self.t.f.v.posts),3)
        self.assertIsNotNone(self.s.confirmation)
        self.field.update(AXTitle='Delete',AXParent='sheet')

    async def press(self):
        await self.tool('mac_control',dict(actions=[click()],effect='delete'))

    async def blocked(self):
        count=len(self.t.f.v.posts)
        with patch.object(lp,'request',return_value=False) as prompt:
            await self.press()
            prompt.assert_called_once()
        self.assertEqual(len(self.t.f.v.posts),count)
        self.assertIsNone(self.s.confirmation)

    async def test_one_spoken_decision_through_two_confirmation_screens(self):
        await self.begin()
        with patch.object(lp,'request',return_value=False) as prompt:
            await self.t.f.run_plan(step('observe'))
            await self.press()
            self.assertEqual(len(self.t.f.v.posts),6)
            self.panel['AXTitle']='Confirm delete resource group practice?'
            self.field.update(AXTitle='Yes',AXParent='final')
            await self.press()
            self.assertEqual(len(self.t.f.v.posts),9)
            prompt.assert_not_called()
        await self.blocked()

    async def test_scope_expanded(self):
        await self.begin()
        self.panel['AXTitle']='Delete resource group practice and linked storage?'
        await self.blocked()

    async def test_changed_subscription(self):
        await self.begin()
        self.page['AXDocument']=DOC.replace('123-ab','456-ab')
        await self.blocked()

    async def test_changed_group(self):
        await self.begin()
        self.page['AXDocument']=DOC.replace('practice','unrelated')
        self.panel['AXTitle']='Delete resource group unrelated?'
        await self.blocked()

    async def test_vm_is_not_its_resource_group(self):
        self.page['AXDocument']=DOC.replace('/overview','/providers/Microsoft.Compute/virtualMachines/practice')
        review=await self.ask(click(),'Yes',effect='delete')
        self.assertNotIn('including',review.question)
        await self.reply('Yes')
        self.assertIsNone(self.s.confirmation)
        self.page['AXDocument']=DOC
        await self.blocked()

    async def test_unclear_modal(self):
        await self.begin()
        self.panel['AXTitle']='Are you sure?'
        await self.blocked()

    async def test_new_speech(self):
        await self.begin()
        await self.request('Inspect the screen')
        await self.blocked()

    async def test_expiry(self):
        await self.begin()
        self.s.confirmation=replace(self.s.confirmation,deadline=0)
        await self.blocked()

    async def test_never_repeat_stage(self):
        await self.begin()
        with patch.object(lp,'request',return_value=False):
            await self.press()
        self.assertEqual(len(self.t.f.v.posts),6)
        await self.blocked()

    async def test_uncertain_click(self):
        await self.begin()
        with patch.object(lp,'request',return_value=False),patch.object(
                self.s.controls,'run',return_value='Stopped. Input uncertain.'):
            await self.press()
        self.assertIsNone(self.s.confirmation)
        self.assertTrue(self.s.goal.unresolved)
        with patch.object(lp,'request',return_value=True) as prompt:
            await self.press()
            prompt.assert_not_called()
        self.assertEqual(len(self.t.f.v.posts),3)

    async def test_optional_scope_requires_another_decision(self):
        await self.begin()
        self.panel['AXChildren']=['option']
        await self.blocked()

    async def test_relabelled_button_cannot_reuse_a_screen(self):
        await self.begin()
        with patch.object(lp,'request',return_value=False):
            await self.press()
        self.panel['AXTitle']='Confirm delete resource group practice?'
        await self.blocked()

    async def test_no_grant_after_negative(self):
        await self.ask(click(),'No',effect='delete')
        await self.tool(lp.ANSWER,dict(allow=False,reply='No'))
        self.assertIsNone(self.s.confirmation)
        self.assertFalse(self.t.f.v.posts)
        with patch.object(lp,'request',return_value=True) as prompt:
            await self.press()
            prompt.assert_not_called()
        self.assertFalse(self.t.f.v.posts)

    async def test_group_name_challenge_no_submit(self):
        await self.begin()
        self.field.update(AXRole='AXTextField',AXTitle='Resource group name',AXValue='')
        with patch.object(lp,'request',return_value=False) as prompt:
            await self.tool('mac_control',dict(actions=[click(),step('type',text='practice')],effect='routine'))
            self.assertEqual(self.t.f.k.steps(),['type'])
            self.field.update(AXRole='AXButton',AXTitle='Delete',AXValue=None)
            await self.press()
            prompt.assert_not_called()
            self.assertEqual(len(self.t.f.v.posts),9)

    async def test_shutdown_confirmation_is_bound_to_host(self):
        self.page.update(AXDocument='https://example.invalid/machines/test',AXTitle='test')
        self.s.review_check=lambda *a:'commit'
        self.field.update(AXParent='sheet',AXTitle='Shut down')
        self.panel['AXTitle']='Shut down lab-42?'
        review=await self.ask(click(),'Yes',effect='commit')
        self.assertIn('lab-42',review.question)
        await self.reply('Yes')
        self.panel['AXTitle']='Confirm shut down lab-42?'
        self.field.update(AXParent='final',AXTitle='Continue')
        with patch.object(lp,'request',return_value=False) as prompt:
            await self.tool('mac_control',dict(actions=[click()],effect='commit'))
            prompt.assert_not_called()
        self.assertEqual(len(self.t.f.v.posts),6)
        self.assertIsNone(self.s.confirmation)

    async def test_payment_cannot_spend_delete_approval(self):
        await self.begin()
        self.field.update(AXTitle='Pay')
        await self.tool('mac_control',dict(actions=[click()],effect='pay'))
        self.assertEqual(len(self.t.f.v.posts),3)
        self.assertIsNone(self.s.confirmation)

    async def test_change_during_revalidation(self):
        await self.begin()
        real=lp.target
        def change(*a,**kw):
            result=real(*a,**kw)
            self.page['AXDocument']=DOC.replace('practice','another')
            return result
        with patch.object(lp,'target',side_effect=change),patch.object(lp,'request',return_value=False):
            await self.press()
        self.assertEqual(len(self.t.f.v.posts),3)
        self.assertIsNone(self.s.confirmation)

    async def test_group_challenge_rechecks_visible_input(self):
        await self.begin()
        self.panel.update(AXTitle='Delete resource group',AXChildren=['challenge'])
        ax=self.s.driver.ax.AXUIElementCopyAttributeValue
        old=ax.side_effect
        field={'AXRole':'AXTextField','AXValue':'practice'}
        ax.side_effect=lambda el,k,out:(0,field.get(k)) if el=='challenge' else old(el,k,out)
        with patch.object(lp,'request',return_value=False) as prompt:
            await self.press()
            prompt.assert_not_called()
        self.assertEqual(len(self.t.f.v.posts),6)

    async def test_empty_challenge_is_not_a_verified_group(self):
        await self.begin()
        self.panel['AXTitle']='Delete resource group'
        await self.blocked()

    async def test_misclassified_yes_cannot_expand_scope(self):
        await self.begin()
        self.panel['AXTitle']='Confirm delete all resource groups?'
        self.field['AXTitle']='Yes'
        self.s.review_check=lambda *a:'routine'
        with patch.object(lp,'request',return_value=False) as prompt:
            await self.tool('mac_control',dict(actions=[click()],effect='routine'))
            prompt.assert_called_once()
        self.assertEqual(len(self.t.f.v.posts),3)
