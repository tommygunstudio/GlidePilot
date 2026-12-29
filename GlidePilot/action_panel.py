"""Provider controls for Mac Live. The native launcher owns persistent keys."""
import asyncio
import os
import threading
import tkinter as tk

import action_models
import live_language
from keychain_field import KeyField
import quick_decisions
import action_provider as provider
from pilot_ui import BG, LIGHT, LINE, PANEL, MINT, MUTED, WARN, PAD, INNER, Button, font, label


class ActionPanel:
    def __init__(self, panel):
        self.panel = panel
        self.invalid = self.testing = False
        try:
            self.claude, self.model = provider.load()
        except ValueError:
            self.invalid = True
            self.claude, self.model = False, provider.SONNET
        self.openai = panel.backend.get()
        from pilot_ui import WIDTH
        p = self.frame = tk.Frame(panel.settings, bg=BG)
        p.place(x=WIDTH, y=0, width=WIDTH, relheight=1)
        tk.Frame(panel.settings, bg=LINE).place(x=WIDTH, y=20, width=1, relheight=.93)
        label(p, 'Action AI', 19, LIGHT, True).place(x=PAD, y=22)
        label(p, 'Switch while muted', 11, MUTED).place(x=PAD+218, y=29)
        self.providers = []
        self.home_modes = []
        for i, name in enumerate(('OpenAI only', 'OpenAI + Claude')):
            def choose(on=bool(i)):
                self.select(on)
            for page, row, y in ((p, self.providers, 76), (panel.home, self.home_modes, 60)):
                b = Button(page, name, choose, 171, 38, style='secondary')
                b.place(x=PAD+i*179, y=y)
                row.append(b)
        self.choices = {}
        label(p, 'Action model', 13, LIGHT, True).place(x=PAD, y=136)
        self.details = p = tk.Frame(self.frame, bg=BG)
        label(p, 'Anthropic API key', 13, LIGHT, True).place(x=PAD, y=0)
        self.key = tk.Entry(p, show='•', font=font(14), relief='flat', bg=PANEL, fg=LIGHT,
                            insertbackground=MINT, exportselection=False, highlightthickness=1,
                            highlightbackground=LINE, highlightcolor=MINT)
        self.key.place(x=PAD, y=24, width=INNER, height=36)
        self.key.insert(0, os.environ.pop('ANTHROPIC_API_KEY', ''))
        self.note = label(p, '', 12, MUTED, wraplength=INNER)
        self.note.place(x=PAD, y=62, width=INNER, height=39)
        self.test = Button(p, 'Test Claude · paid', self.probe, 174, 38, style='secondary')
        self.test.place(x=PAD, y=104)
        self.openai_field = KeyField(self, 'OpenAI', panel.key, panel.key_note, 154, 27)
        self.openai_field.button.place(x=PAD+196, y=56)
        self.anthropic_field = KeyField(self, 'Anthropic', self.key, self.note, 168, 38)
        self.anthropic_field.button.place(x=PAD+182, y=104)
        label(p, 'Test sends one generated image only.', 11, MUTED).place(x=PAD, y=144)
        self.info = label(self.frame, '', 12, LIGHT, wraplength=INNER)
        self.web = Button(self.frame, 'Public web search', self.toggle_web, INNER, 32, tail='switch')
        self.web.place(x=PAD, y=423)
        self.speech_check = Button(self.frame, 'AI speech check · OpenAI', self.toggle_speech_check,
                                   INNER, 32, tail='switch')
        self.speech_check.place(x=PAD,y=459)
        self.language = live_language.load()
        label(self.frame, 'Live language', 13, LIGHT, True).place(x=PAD, y=497, height=38)
        self.language_button = Button(self.frame, self.language, self.language_menu, INNER-120, 38, tail='down')
        self.language_button.place(x=PAD+120, y=497)
        self.only = tk.Frame(self.frame, bg=PANEL)
        for i, (title, model) in enumerate((('Speech and video', 'OpenAI Live'),
                                             ('View-only drawings', 'OpenAI Terra'),
                                             ('API key required', 'OpenAI only'))):
            label(self.only, title, 13, LIGHT, bg=PANEL).place(x=14, y=14+42*i)
            label(self.only, model, 13, MINT, True, bg=PANEL).place(x=INNER-14, y=14+42*i, anchor='ne')
        self.refresh()

    def toggle_web(self):
        import local_flags, public_lookup
        if self.panel.stop is not None:
            return
        try:
            local_flags.save(public_lookup.DISABLED, not local_flags.enabled(public_lookup.DISABLED))
        except OSError:
            self.panel.notice_text('Could not change public search.',True)
        self.show_info()

    def toggle_speech_check(self):
        from tkinter import messagebox
        import local_flags, search_speech
        if self.panel.stop is not None:
            return
        enable = not local_flags.enabled(search_speech.OPT_IN)
        if enable and not messagebox.askyesno(
                'AI speech check',
                'For public software questions, send up to 12 seconds of already shared audio '
                'to OpenAI for a second transcription? It costs about $0.0045 per minute of audio. '
                'GlidePilot keeps no audio file. Requires Public web search.',
                parent=self.panel.win):
            return
        try:
            local_flags.save(search_speech.OPT_IN, enable)
        except OSError:
            self.panel.notice_text('Could not change the AI speech check.',True)
        self.show_info()

    def language_menu(self):
        if self.panel.stop is not None:
            return
        button = self.language_button
        menu = tk.Menu(button, tearoff=False)
        for value in live_language.CHOICES:
            prefix = '✓   ' if value == self.language else '     '
            menu.add_command(label=prefix+value, command=lambda v=value: self.select_language(v))
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty()+button.h)
        finally:
            menu.destroy()

    def select_language(self, value):
        if self.panel.stop is not None or value == self.language:
            return
        try:
            live_language.save(value)
        except OSError:
            self.panel.notice_text('Could not save the Live language.', True)
            self.info.configure(text='Could not save the Live language. Your previous choice is still active.', fg=WARN)
            return
        self.language = value
        self.language_button.effect(text=value)
        self.show_info()

    def status(self, message='', warn=False):
        if message:
            self.note.configure(text=message, fg=WARN if warn else MUTED)
        else:
            self.anthropic_field.describe()

    def open(self):
        if self.panel.stop is None:
            self.panel.switch(self.panel.settings)
            self.status('Choose a provider to repair the saved choice.' if self.invalid else '', self.invalid)

    def load_saved_keys(self):
        # Only the packaged entry point links this class. Tests and source runs stay offline.
        from Foundation import NSClassFromString
        store = NSClassFromString('GPKeychain')
        self.openai_field.load(store)
        self.anthropic_field.load(store)
        # The first hint was written while both fields were still empty.
        self.panel.hint()

    def probe(self):
        if not self.claude or self.testing or self.panel.stop is not None:
            return
        key, model = self.key.get().strip(), self.model
        if not provider.valid(key):
            self.status('Enter an Anthropic key beginning with sk-ant-.', True)
            self.key.focus_set()
            return
        self.testing = True
        self.test.configure(state='disabled')
        self.status('Testing '+provider.MODELS[model]+'…')
        def run():
            import claude_worker
            try:
                asyncio.run(claude_worker.probe(key, model))
                result = (provider.MODELS[model]+' responded to the test image.', False)
            except Exception as exc:
                result = (claude_worker.error_text(exc), True)
            self.panel.events.put(('claude_test', result))
        threading.Thread(target=run, daemon=True).start()

    def select(self, claude, model=None):
        if self.panel.stop is not None or self.testing:
            self.panel.backend.set(self.model if self.claude else self.openai)
            return
        model = model or self.model
        try:
            provider.save(claude, model)
        except OSError:
            self.panel.backend.set(self.model if self.claude else self.openai)
            self.panel.notice_text('Could not save the action provider.', True)
            self.status('Could not save the action provider.', True)
            return
        self.invalid = False
        self.claude, self.model = claude, model
        self.refresh()
        self.panel.show_time_limit()
        self.panel.render_memory()

    def refresh(self):
        panel = self.panel
        models = provider.MODELS if self.claude else {m:action_models.LABELS[m] for m in action_models.MENU_CHOICES}
        panel.backend.set(self.model if self.claude else self.openai)
        panel.session_menu.entryconfigure(quick_decisions.MENU, state='disabled' if self.claude else 'normal')
        for buttons in (self.providers, self.home_modes):
            for i, button in enumerate(buttons):
                button.effect(style='start' if self.claude == bool(i) else 'secondary')
        if self.claude:
            self.only.place_forget()
            self.details.place(x=0, y=208, width=INNER+2*PAD, height=163)
        else:
            self.details.place_forget()
            self.only.place(x=PAD, y=226, width=INNER, height=128)
        self.info.place(x=PAD, y=371 if self.claude else 356, width=INNER, height=51 if self.claude else 66)
        for button in (*self.choices.values(), *panel.model_buttons.values()):
            button.destroy()
        panel.model_buttons.clear()
        self.choices.clear()
        panel.model_menu.delete(0,'end')
        for i,(model,name) in enumerate(models.items()):
            title = name.split()[0] if self.claude else action_models.short_name(model)
            def choose(m=model):
                panel.choose_model(m)
            panel.model_menu.add_radiobutton(label=name, value=model, variable=panel.backend,
                                             command=choose)
            width = 85 if self.claude else 65
            home = Button(panel.home, title, choose, width-4, 35, style='secondary')
            home.place(x=PAD+94+i*width, y=176)
            panel.model_buttons[model] = home
            width = 119 if self.claude else 89
            choice = Button(self.frame, name if self.claude else title, choose, width-7, 38)
            choice.place(x=PAD+i*width, y=163)
            self.choices[model] = choice
        self.status()
        self.show_info()
        self.paint()

    def show_info(self):
        import local_flags, public_lookup, search_speech
        self.web.effect(on=not local_flags.enabled(public_lookup.DISABLED))
        self.speech_check.effect(on=local_flags.enabled(search_speech.OPT_IN))
        self.info.configure(fg=LIGHT, text=(
            'Claude gets screenshots, speech text and context. ' if self.claude else
            'Only OpenAI receives speech, screens and context. ') +
            ('Claude' if self.claude else 'Terra')+' search · 1¢ each plus tokens, up to two.')

    def paint(self):
        self.panel.intelligence_label.configure(text='Claude' if self.claude else 'Control AI')
        for model, button in self.choices.items():
            button.effect(style='start' if model == self.panel.backend.get() else 'secondary')
