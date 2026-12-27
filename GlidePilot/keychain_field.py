"""Per-provider Settings controls. Only the normal signed Mac app enables Keychain."""
import tkinter as tk
from tkinter import messagebox

import action_provider
from pilot_ui import Button, MINT, MUTED, WARN


def valid(provider, value):
    if provider == 'Anthropic':
        return action_provider.valid(value)
    return (provider == 'OpenAI' and value.startswith('sk-') and not value.startswith('sk-ant-')
            and 20 <= len(value) <= 1024 and all(33 <= ord(c) <= 126 for c in value))


class KeyField:
    def __init__(self, owner, provider, entry, note, width, height):
        self.owner, self.provider = owner, provider
        self.entry, self.note = entry, note
        self.store = None
        self.saved = self.retry = False
        self.value = tk.StringVar(entry, entry.get())
        entry.configure(textvariable=self.value)
        self.value.trace_add('write', self.edited)
        self.button = Button(entry.master, 'Save to Keychain', self.manage, width, height, style='secondary')
        self.describe()

    def edited(self, *_):
        self.saved = self.retry = False
        self.describe()

    def describe(self):
        if self.retry:
            text, color = 'Keychain unavailable. Retry to load the key.', WARN
        elif self.saved:
            text, color = 'Saved in your Mac Keychain.', MINT
        elif self.value.get():
            text, color = 'For this run only. Save to keep it.', MUTED
        else:
            text, color = f'Enter your {self.provider} API key.', MUTED
        self.note.configure(text=text, fg=color)
        self.button.effect(text='Retry Keychain' if self.retry else 'Forget key…' if self.saved else 'Save to Keychain')

    def load(self, store):
        self.store = store
        # Explicit environment keys are session-only overrides. Never auto-save them.
        if self.value.get() or store is None:
            return
        try:
            result = store.readKey_(self.provider)
        except Exception:
            result = None
        self.retry = result is None
        if result:
            if not valid(self.provider, result):
                self.note.configure(text='Invalid saved key. Enter a replacement.', fg=WARN)
                return
            self.value.set(str(result))
            self.saved = True
        self.describe()

    def manage(self):
        if self.owner.panel.stop is not None or self.owner.testing:
            return
        if self.store is None:
            self.note.configure(text='Keychain requires the built Mac app.', fg=WARN)
            return
        if self.retry:
            self.load(self.store)
            return
        if self.saved:
            if not messagebox.askyesno(f'Forget {self.provider} key?',
                    'Remove this key from this Mac and clear the field? The provider account stays active.',
                    parent=self.entry.winfo_toplevel(), default='no'):
                return
            try:
                removed = self.store.forgetKey_(self.provider)
            except Exception:
                removed = False
            if removed:
                self.value.set('')
            else:
                self.note.configure(text='Keychain could not remove the key.', fg=WARN)
            return
        key = self.value.get().strip()
        if not valid(self.provider, key):
            self.note.configure(text=f'Check the {self.provider} key. Nothing saved.', fg=WARN)
            return
        try:
            saved = self.store.saveKey_forProvider_(key, self.provider)
        except Exception:
            saved = False
        if not saved:
            self.note.configure(text='Could not verify the save. Check Keychain.', fg=WARN)
            return
        self.value.set(key)
        self.saved = True
        self.describe()
