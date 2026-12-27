"""Settings behaviour with a fake store. Never read the login Keychain here."""
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from keychain_field import KeyField, valid

OPENAI = 'sk-proj-'+'o'*24
CLAUDE = 'sk-ant-'+'a'*24


class Launch(unittest.TestCase):
    def test_home_hint_refreshes_after_keys_load(self):
        from action_panel import ActionPanel
        order = Mock()
        panel = ActionPanel.__new__(ActionPanel)
        panel.panel, panel.openai_field, panel.anthropic_field = order.panel, order.openai, order.anthropic
        with patch('Foundation.NSClassFromString', return_value=None):
            panel.load_saved_keys()
        self.assertEqual([c[0] for c in order.mock_calls], ['openai.load','anthropic.load','panel.hint'])


class Field(unittest.TestCase):
    def setUp(self):
        self.store = Mock()
        self.field = f = KeyField.__new__(KeyField)
        f.owner = SimpleNamespace(panel=SimpleNamespace(stop=None), testing=False)
        f.provider = 'Anthropic'
        f.value, f.note, f.entry, f.button = Mock(), Mock(), Mock(), Mock()
        f.saved = f.retry = False
        f.value.get.return_value = ''
        f.store = self.store

    def test_provider_validation(self):
        for provider, good, wrong in [('Anthropic', CLAUDE, OPENAI), ('OpenAI', OPENAI, CLAUDE)]:
            self.assertTrue(valid(provider, good))
            for bad in ('', wrong, good+' ', good+'\n', good*60, 'sk-ant-short'):
                self.assertFalse(valid(provider, bad))

    def test_session_override(self):
        self.field.value.get.return_value = CLAUDE
        self.field.load(self.store)
        self.assertFalse(self.field.saved)
        self.assertFalse(self.store.mock_calls)

    def test_denied_retry_is_read_only(self):
        self.store.readKey_.side_effect = [None, CLAUDE]
        self.field.load(self.store)
        self.assertTrue(self.field.retry)
        self.field.manage()
        self.field.value.set.assert_called_once_with(CLAUDE)
        self.assertTrue(self.field.saved)
        self.store.saveKey_forProvider_.assert_not_called()
        self.store.forgetKey_.assert_not_called()

    def test_invalid_saved_key_does_not_cross_providers(self):
        self.store.readKey_.return_value = OPENAI
        self.field.load(self.store)
        self.field.value.set.assert_not_called()
        self.assertNotIn(OPENAI, str(self.field.note.mock_calls))

    def test_save_failure_is_not_reported_as_success(self):
        self.field.value.get.return_value = CLAUDE
        self.store.saveKey_forProvider_.side_effect = RuntimeError(CLAUDE)
        self.field.manage()
        self.assertFalse(self.field.saved)
        self.assertNotIn(CLAUDE, str(self.field.note.mock_calls))
        self.field.value.set.assert_not_called()

    def test_forget_needs_confirmation_and_success(self):
        self.field.saved = True
        with patch('keychain_field.messagebox.askyesno', side_effect=[False, True, True]):
            self.field.manage()
            self.store.forgetKey_.assert_not_called()
            self.store.forgetKey_.return_value = False
            self.field.manage()
            self.field.value.set.assert_not_called()
            self.store.forgetKey_.return_value = True
            self.field.manage()
            self.store.forgetKey_.assert_called_with('Anthropic')
            self.field.value.set.assert_called_once_with('')

    def test_busy_or_empty_cannot_write_or_delete(self):
        self.field.manage()
        self.field.value.get.return_value = CLAUDE
        self.field.owner.testing = True
        self.field.manage()
        self.field.owner.testing = False
        self.field.owner.panel.stop = object()
        self.field.manage()
        self.assertFalse(self.store.mock_calls)
