"""Nonactivating command card, owned and pumped by the Mac menu bar."""
from collections import deque
import asyncio
import queue
import subprocess
import threading
import time

import AppKit as A
import Quartz
import objc

import command_shortcut as keys
import host
import local_flags
import quick_command as commands
from menu_bar import color, GPControlButton
from panel_recovery import bounds
from voice_goals import Conversation

VOICE = host.DATA/'command-voice.txt'
WIDTH, HEIGHT = 540, 240


def position(point, visible, size=(WIDTH,HEIGHT)):
    x, y = point
    l, b, w, h = visible
    width, height = size
    left = x+18 if x+18+width <= l+w else x-width-18
    return (max(l, min(left, l+w-width)), max(b, min(y-height+32, b+h-height)))


class GPCommandWindow(A.NSPanel):
    def canBecomeKeyWindow(self):
        return True

    def canBecomeMainWindow(self):
        return False

    def cancelOperation_(self, sender):
        self.actions.append('close')

    def performKeyEquivalent_(self, event):
        if event.keyCode() == 53:
            self.actions.append('close')
            return True
        if event.modifierFlags() & A.NSEventModifierFlagCommand:
            action = {'a':'selectAll:', 'v':'paste:', 'c':'copy:', 'x':'cut:'}.get(event.charactersIgnoringModifiers())
            if action and self.firstResponder().respondsToSelector_(action):
                return A.NSApp().sendAction_to_from_(action, self.firstResponder(), self)
        return objc.super(GPCommandWindow, self).performKeyEquivalent_(event)


class GPCommandTarget(A.NSObject):
    @objc.IBAction
    def performCommand_(self, sender):
        self.actions.append(str(sender.identifier()))


class Card:
    def __init__(self):
        mask = A.NSWindowStyleMaskNonactivatingPanel | A.NSWindowStyleMaskBorderless
        w = self.window = GPCommandWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            A.NSMakeRect(0,0,WIDTH,HEIGHT), mask, A.NSBackingStoreBuffered, False)
        self.target = GPCommandTarget.alloc().init()
        self.actions = self.target.actions = w.actions = deque()
        w.setTitle_('GlidePilot Quick Command')
        w.setReleasedWhenClosed_(False)
        w.setOpaque_(False)
        w.setBackgroundColor_(A.NSColor.clearColor())
        w.setHasShadow_(True)
        w.setHidesOnDeactivate_(False)
        w.setFloatingPanel_(True)
        w.setLevel_(A.NSStatusWindowLevel)
        w.setAnimationBehavior_(A.NSWindowAnimationBehaviorNone)
        w.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 A.NSWindowCollectionBehaviorFullScreenAuxiliary |
                                 A.NSWindowCollectionBehaviorIgnoresCycle)
        body = self.body = w.contentView()
        body.setWantsLayer_(True)
        layer = body.layer()
        layer.setBackgroundColor_(color('101A28').CGColor())
        layer.setCornerRadius_(19)
        layer.setBorderColor_(color('35465B').CGColor())
        layer.setBorderWidth_(1)
        self.title = self.label(201, 14, '68E5C6')
        self.title.setFrameSize_((436,22))
        self.label(47, 12, 'A9BED1')
        self.hint = self.last
        scroll = A.NSScrollView.alloc().initWithFrame_(A.NSMakeRect(18,108,504,85))
        scroll.setHasVerticalScroller_(True)
        scroll.setDrawsBackground_(False)
        result = self.result = A.NSTextView.alloc().initWithFrame_(A.NSMakeRect(0,0,482,85))
        result.setEditable_(False)
        result.setDrawsBackground_(False)
        result.setFont_(A.NSFont.systemFontOfSize_(15))
        result.setTextColor_(color('F1F7FC'))
        result.setVerticallyResizable_(True)
        result.setMaxSize_((482,100000))
        scroll.setDocumentView_(result)
        body.addSubview_(scroll)
        field = self.field = A.NSTextField.alloc().initWithFrame_(A.NSMakeRect(18,72,504,31))
        field.setFont_(A.NSFont.systemFontOfSize_(17))
        field.setPlaceholderString_('Ask about your screen or type a command')
        field.setUsesSingleLineMode_(True)
        field.setTarget_(self.target)
        field.setIdentifier_('submit')
        field.setAction_('performCommand:')
        field.cell().setSendsActionOnEndEditing_(False)
        body.addSubview_(field)
        self.button('close','×',482,40,198)
        self.mic = self.button('voice','Voice',18,100)
        self.copy = self.button('copy','Copy',126,66)
        self.new = self.button('new','New',200,60)
        self.act = self.button('act','Run on Mac',268,112)
        self.send = self.button('submit','Ask / Show',388,134,12,True)

    def label(self,y,size,ink):
        v = self.last = A.NSTextField.labelWithString_('')
        v.setFrame_(A.NSMakeRect(20,y,502,20))
        v.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        v.setTextColor_(color(ink))
        v.setFont_(A.NSFont.systemFontOfSize_weight_(size, A.NSFontWeightMedium))
        self.body.addSubview_(v)
        return v

    def button(self, name, title, x, width, y=12, primary=False):
        b = GPControlButton.alloc().initWithFrame_(A.NSMakeRect(x,y,width,30))
        b.setIdentifier_(name)
        b.setButtonType_(A.NSButtonTypeMomentaryChange)
        b.setBordered_(False)
        b.setTitle_(title)
        b.setFont_(A.NSFont.systemFontOfSize_weight_(13, A.NSFontWeightSemibold))
        b.setContentTintColor_(color('092A27' if primary else 'EDF5FA'))
        b.setWantsLayer_(True)
        b.layer().setCornerRadius_(11)
        b.layer().setBackgroundColor_(color('68E5C6' if primary else '2B3C50').CGColor())
        b.setTarget_(self.target)
        b.setAction_('performCommand:')
        self.body.addSubview_(b)
        return b

    def show(self, message, edit=True):
        self.result.setString_(message)
        self.result.scrollRangeToVisible_((0,0))
        if edit:
            self.window.makeKeyAndOrderFront_(None)
            self.window.makeFirstResponder_(self.field)
        else:
            self.window.orderFrontRegardless()


class Commands:
    def __init__(self, bar):
        self.bar, self.p = bar, bar.p
        self.card = self.stop = self.down = self.release = self.speaker = None
        self.events = queue.SimpleQueue()
        self.history = deque(maxlen=4)
        self.owner = object()
        self.turn = 0
        self.last_check = 0
        self.last_text = None
        self.dialog = Conversation()
        self.shortcut = keys.Shortcut()
        self.warning = ''
        try:
            self.shortcut.choose(keys.read(), persist=False)
        except RuntimeError:
            self.warning = 'Shortcut busy · choose another'
        try:
            self.login = keys.login()
        except Exception:
            self.login = 'Unavailable'
        self.timer = bar.root.after(25, self.tick)

    def idle(self):
        p = self.p
        return (not (p.stop or p.agent or p.typing_cancel or p.proactive.running or p.proactive.listener
                     or p.provider.testing or p.win.grab_current()) and p.page in (p.home,p.settings))

    def silence(self):
        if self.speaker and self.speaker.poll() is None:
            self.speaker.terminate()
        self.speaker = None

    def dismiss(self):
        self.down = None
        self.silence()
        if self.stop:
            self.stop.set()
        self.dialog = Conversation()
        self.history.clear()
        if self.card:
            self.card.actions.clear()
            self.card.window.orderOut_(None)
            self.card.field.setStringValue_('')
            self.card.result.setString_('')

    def close(self):
        self.bar.root.after_cancel(self.timer)
        self.dismiss()
        self.shortcut.close()
        if self.card:
            self.card.window.close()

    def dispatch(self, key):
        if key == 'quick':
            self.open()
        elif key == 'quickLogin':
            self.login = keys.login(True)
        elif key == 'quickVoice':
            local_flags.save(VOICE, not local_flags.enabled(VOICE))
        elif key.startswith('quickKey:'):
            self.shortcut.choose(key.split(':',1)[1])
            self.warning = ''
        self.bar.menu_key = None

    def open(self):
        if self.stop:
            self.dismiss()
            return
        if not self.idle() or not commands.proactive_actions.unlocked():
            return
        self.dismiss()
        if not self.card:
            self.card = Card()
        c = self.card
        pos = A.NSEvent.mouseLocation()
        self.pointer = tuple(Quartz.CGEventGetLocation(Quartz.CGEventCreate(None)))
        screen = next((s for s in A.NSScreen.screens() if A.NSPointInRect(pos,s.frame())), A.NSScreen.mainScreen())
        c.window.setFrameOrigin_(position(pos,bounds(screen.visibleFrame())))
        self.driver = self.bar.pilot.mac_driver()
        self.control = bool(self.p.actions.get())
        self.provider = self.p.provider.claude
        self.model = self.p.backend.get()
        self.capture_front()
        self.render('Type a request and press Return. Try “List my goals” or “Where do I export?”\n'
                    'Voice uses paid OpenAI transcription. Review what you said before submitting.')

    def capture_front(self):
        front = self.driver.workspace.frontmostApplication()
        self.app = str(front.localizedName()) if front else 'Desktop'
        self.anchor = commands.focus(self.driver, False)
        self.active = commands.focus(self.driver, True) if self.control else None

    def render(self, message, edit=True):
        c = self.card
        c.field.setEnabled_(not self.stop)
        c.mic.setTitle_('Finish' if self.release else 'Voice' if local_flags.enabled(VOICE) else 'Enable voice')
        c.mic.setEnabled_(not self.stop or bool(self.release))
        c.copy.setEnabled_(not self.stop)
        c.new.setEnabled_(not self.stop)
        c.act.setHidden_(not self.control)
        c.act.setEnabled_(not self.stop)
        self.last_text = None
        self.update_label()
        c.title.setStringValue_('GlidePilot   /   '+self.app+'   ·   '+('Control available' if self.control else 'View only'))
        provider = 'Claude' if self.provider else 'OpenAI'
        detail = ' + selection on Run' if self.control else ''
        c.hint.setStringValue_('Paid '+provider+' AI  ·  All displays + this chat'+detail+'  ·  Local commands free')
        c.show(message, edit)

    def update_label(self):
        c = self.card
        text = str(c.field.stringValue())
        if self.last_text == text:
            return
        self.last_text = text
        kind = commands.route(text)[0] if 0<len(text)<=2000 else 'ask'
        local = {'navigate':'Navigate', 'clear':'Clear', 'goal':'Local goal', 'stop':'Cancel'}
        c.send.setTitle_('Cancel' if self.stop else local.get(kind, 'Ask / Show'))
        c.act.setHidden_(not self.control or kind!='ask')

    def start(self, fn, *args, voice=False):
        self.silence()
        self.p.proactive.alerts.suspend()
        self.p.command_status = 'Starting mic' if voice else 'Working…'
        token = self.stop = self.p.quick_busy = threading.Event()
        def report(kind, value):
            if kind in ('annotation','progress','listening'):
                self.events.put((token, kind, value))
        def work():
            try:
                result = fn(*args, token, report)
                report_kind = 'voice' if voice else 'result'
            except commands.Problem as exc:
                report_kind, result = 'error', str(exc)
            except (Exception, asyncio.CancelledError):
                report_kind, result = 'error', 'Unable to verify the request. Check access and the last result.'
            self.events.put((token,report_kind,result))
        threading.Thread(target=work,daemon=True).start()

    def record(self):
        p = self.p
        if self.stop:
            if self.release:
                self.release.set()
            return
        if not local_flags.enabled(VOICE):
            local_flags.save(VOICE, True)
            self.bar.menu_key = None
            self.render('Voice enabled. Hold your shortcut or click Voice to start. Release or click Finish to send audio to OpenAI. Cancel discards it before upload.')
            return
        key = p.key.get().strip()
        if not key or key.startswith('sk-ant-') or p.mic.current()<0:
            return self.render('Check the OpenAI key and microphone in Settings.')
        release = self.release = threading.Event()
        def record(device, language, stop, report):
            return commands.speech(device, key, language, stop, release, report)
        self.start(record, p.inputs[p.mic.current()], p.provider.language, voice=True)
        self.render('Starting microphone…', False)

    def submit(self, act):
        p, c = self.p, self.card
        text = str(c.field.stringValue()).strip()
        if self.stop:
            self.dismiss()
            return
        if not self.idle() or not self.unlocked():
            return self.dismiss()
        if not text or len(text)>2000:
            return self.render('Enter a command up to 2,000 characters.')
        if (self.provider != p.provider.claude or self.model != p.backend.get()
                or self.control != bool(p.actions.get())):
            return self.render('Settings changed. Choose New to start again.')
        kind, args = commands.route(text)
        if kind!='goal':
            self.dialog.pending = None
        if kind=='stop':
            return self.dismiss()
        if kind=='clear':
            self.bar.pilot.overlay.clear()
            return self.render('Annotations cleared.')
        if kind=='goal':
            self.turn += 1
            result = p.proactive.voice_request(self.dialog,args,self.turn,text,self.idle)
            c.field.setStringValue_('')
            return self.render(result)
        if act and not self.control:
            return self.render('Control my Mac is off.')
        if kind=='navigate':
            if not self.control:
                return self.render('Control my Mac is off. Ask where to find it for guidance.')
            self.start(commands.navigate, self.driver, self.active, args)
        else:
            key = (p.provider.key if self.provider else p.key).get().strip()
            if p.provider.invalid or not key or (not self.provider and key.startswith('sk-ant-')):
                return self.render('Check the selected provider and key in Settings.')
            settings = dict(app=self.app,model=self.model,language=p.provider.language,key=key,claude=self.provider)
            def run(*args):
                return asyncio.run(commands.run_ai(*args))
            self.start(run,self.driver,self.active if act else self.anchor,self.pointer,act,
                       text,list(self.history),self.owner,settings)
        self.request = text if kind=='ask' else ''
        c.field.setStringValue_('')
        c.window.orderOut_(None)  # Return the keyboard and expose the entire target.

    def action(self, key):
        c = self.card
        if key == 'close':
            self.dismiss()
        elif key == 'voice':
            self.record()
        elif key == 'new':
            self.open()
        elif key == 'copy':
            board = A.NSPasteboard.generalPasteboard()
            board.clearContents()
            board.setString_forType_(c.result.string(),A.NSPasteboardTypeString)
        elif key in ('submit','act'):
            self.submit(key=='act')

    def receive(self, token, kind, value):
        if token is not self.stop:
            return
        if kind == 'annotation':
            if not token.is_set():
                self.bar.pilot.overlay.apply(value)
            return
        if kind in ('listening','progress'):
            self.p.command_status = value or 'Listening…'
            if self.release and not token.is_set():
                if kind=='progress':
                    self.release = None
                self.render(value or 'Listening…  Release the shortcut or click Finish.', False)
            return
        self.stop = self.p.quick_busy = self.release = None
        if token.is_set():
            self.dismiss()
            return
        if kind=='voice':
            self.card.field.setStringValue_(value)
            return self.render('Review the transcript. Press Return or edit it first.')
        if kind=='result':
            self.capture_front()
        if kind=='result' and self.request:
            self.history.append(dict(request=self.request, result=value[:1500]))
        self.render(value, False)
        if kind=='result' and self.p.spoken.get() and value:
            self.silence()
            self.speaker = subprocess.Popen(host.say(),stdin=subprocess.PIPE)
            self.speaker.stdin.write(value[:600].encode())
            self.speaker.stdin.close()

    def pump(self):
        while self.shortcut.events:
            pressed, stamp = self.shortcut.events.popleft()
            if pressed:
                if self.down is None:
                    if self.card and self.card.window.isVisible() and not self.stop and self.idle():
                        self.silence()
                        self.card.window.makeKeyAndOrderFront_(None)
                        self.card.window.makeFirstResponder_(self.card.field)
                    else:
                        self.open()
                    if self.card and self.card.window.isVisible() and not self.stop:
                        self.down = stamp
            else:
                if self.down and self.release:
                    self.release.set()
                self.down = None
        c = self.card
        if not c or not (self.stop or c.window.isVisible()):
            return
        if not self.idle() or (time.monotonic()-self.last_check>.25 and not self.unlocked()):
            self.dismiss()
        if c.window.isVisible():
            self.update_label()
        if self.down and not self.stop and time.monotonic()-self.down>.26 and local_flags.enabled(VOICE):
            self.record()
        while c.actions:
            self.action(c.actions.popleft())
        while not self.events.empty():
            self.receive(*self.events.get_nowait())

    def unlocked(self):
        self.last_check = time.monotonic()
        return commands.proactive_actions.unlocked()

    def tick(self):
        try:
            self.pump()
        except Exception as exc:
            import diagnostics
            diagnostics.current('ui.exception',exc=exc)
            self.dismiss()
        self.timer = self.bar.root.after(25, self.tick)
