"""Mac status item and nonactivating controls. Tk owns all session state."""
from collections import deque
from dataclasses import dataclass
import os
import math
import time

import AppKit as A
import objc

import action_models
import action_provider
import codex_test
import demo_panel
import diagnostics
import live_cost
import host
import local_flags
import quick_decisions
from panel_recovery import bounds
from stream_panel import CHAT_MENU, TIME_OPTIONS

FULL_APP = host.DATA / 'full-window.txt'
POSITIONS = ('Top center', 'Top left', 'Top right', 'Bottom left', 'Bottom right')
HEIGHT = 44


def placement(visible, width, position):
    x, y, w, h = visible
    left = x + (w-width)/2
    if position.endswith('left'):
        left = x+12
    if position.endswith('right'):
        left = x+w-width-12
    bottom = y+h-HEIGHT-10 if position.startswith('Top') else y+10
    return round(max(x, min(left, x+w-width))), round(max(y, min(bottom, y+h-HEIGHT))), width, HEIGHT


@dataclass(frozen=True)
class State:
    title: str
    detail: str
    primary: str
    mic: str = ''
    query: str = ''
    question: str = ''


SHORT_STATUS = {
    'Checking the current state…':'Looking…', 'Checking the shared view…':'Reading view…',
    'Checking the screen…':'Reading view…', 'Looking closer…':'Zooming in…',
    'Opening the app…':'Opening app…', 'Opening the site…':'Opening site…',
    'Checking the target…':'Checking target', 'Searching files…':'Finding files…',
    'Running steps…':'Running steps…', 'Drawing guide…':'Drawing…',
    'Making a card…':'Making card…', 'Making preview…':'Previewing…',
    'Drawing steps…':'Drawing steps…', 'Clearing guides…':'Clearing…',
    'Annotations cleared.':'Guides cleared', 'Card shown.':'Card ready', 'Guide drawn.':'Guide ready',
    **{f'{n} steps shown.':f'{n} steps ready' for n in range(2,7)}
}


def running(p):
    return getattr(p,'proactive',None) and p.goal_running() is True


def listening(p):
    return getattr(getattr(p,'proactive',None),'listener',None) is not None and getattr(p.proactive,'view',None)=='voice'


def session_token(p):
    if listening(p):return p.proactive.listener
    return p.proactive.running if running(p) else (p.agent or p.stop or p.typing_cancel)


def state(p):
    if listening(p):
        return State('Voice goals', 'Local mic', 'Stop listening')
    if running(p):
        return State('Proactive', 'Mic off · working', 'Stop task')
    if p.agent:
        return State('MCP', 'Recording' if p.agent.clip else 'Mic off', 'Stop MCP')
    mode = 'Control' if p.actions.get() else 'View only'
    if getattr(p,'goals_only',False) is True:mode='Voice goals'
    if not p.stop:
        if getattr(p,'shutdown_verified',None) is False:
            return State('Check mic', 'End unverified', 'Start')
        if p.typing_cancel:
            return State('Typing test', 'Mic off', 'Cancel')
        if p.page not in (p.home, p.settings):
            return State('Settings', 'Mic off', 'Show')
        badge = getattr(getattr(p,'proactive',None),'badge','')
        until = getattr(p, 'quick_done_until', 0)
        if isinstance(until, (int, float)) and time.monotonic() < until:
            return State('Done', 'Mic off', 'Start')
        return State(mode, badge if isinstance(badge,str) and badge else 'Muted', 'Start')
    if p.stop.is_set():
        return State('Ending…', '', '')
    if p.testing:
        return State('Demo test' if p.rehearsing else 'API test', 'Mic off', 'End test')
    query=getattr(p,'search_query','')
    if not isinstance(query,str):query=''
    if getattr(p,'command',False) is True:
        title = p.live_status
        if title not in ('Listening', 'Working', 'Speaking'):
            title = 'Starting…'
        now = time.monotonic()
        meter = getattr(getattr(p.source, 'speaker', None), 'meter', None)
        if title == 'Working':
            if isinstance(meter, tuple) and now-meter[0] < .35:
                title = 'Speaking'
            elif isinstance(p.activity, tuple) and now < p.activity[1]:
                title = SHORT_STATUS.get(p.activity[0], title)
        detail = ('' if title in ('Starting…','Listening') else 'Mic off · ') + mode
        return State(title, detail, 'Cancel',query=query)
    muted = p.source is not None and p.source.mic.muted
    title = 'Mic muted' if muted else p.live_status
    if title not in ('Listening', 'Working', 'Speaking', 'Mic muted', 'Local navigation'):
        title = 'Connecting…' if not p.source or 'onnect' in title or 'Starting' in title else 'Live'
    if not muted and not p.local:
        reveal = getattr(p.live_overlay,'progress','')
        if isinstance(reveal,str) and reveal:
            title = reveal
        elif isinstance(p.activity,tuple) and time.monotonic()<p.activity[1]:
            title = SHORT_STATUS.get(p.activity[0],title)
    if not muted and getattr(p,'aside',False) is True:
        title = 'Say “GlidePilot”'
    question = ''
    if not muted and getattr(getattr(p,'review',None),'voice_only',False) is True:
        title = 'Yes or no?'
        question = ' '.join(p.review.question.split())
    if p.local:
        mode = 'Local'
    if p.clip_name:
        mode += ' · REC'
    elif not p.local and p.fees['text'].startswith('$2 alert'):
        mode += ' · $2 alert'
    return State(title, mode, 'End & mute', ('Unmute mic' if muted else 'Mute mic') if p.source else '',
                 query, question)


class GPControlPanel(A.NSPanel):
    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


class GPControlButton(A.NSButton):
    def acceptsFirstMouse_(self, event):
        return True


class GPMenuTarget(A.NSObject):
    # AppKit may still be tracking a menu. Dispatch after returning to Tk.
    @objc.IBAction
    def selectAction_(self, sender):
        session = self.menu_session if isinstance(sender, A.NSMenuItem) else self.session
        self.pending.append((str(sender.identifier()), session))

    def menuWillOpen_(self, menu):
        self.tracking = True
        self.menu_session = self.session

    def menuDidClose_(self, menu):
        self.tracking = False


def color(value):
    return A.NSColor.colorWithSRGBRed_green_blue_alpha_(
        *(int(value[i:i+2], 16)/255 for i in (0, 2, 4)), 1)


def symbol(name, size):
    image = A.NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    config = A.NSImageSymbolConfiguration.configurationWithPointSize_weight_(size, A.NSFontWeightMedium)
    return image.imageWithSymbolConfiguration_(config)


class Controls:
    def __init__(self, target):
        self.target = target
        self.last = self.frame = None
        self.position = POSITIONS[0]
        mask = A.NSWindowStyleMaskNonactivatingPanel | A.NSWindowStyleMaskBorderless
        w = self.window = GPControlPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            A.NSMakeRect(0, 0, 210, HEIGHT), mask, A.NSBackingStoreBuffered, False)
        w.setReleasedWhenClosed_(False)
        w.setTitle_('GlidePilot controls')
        w.setOpaque_(False)
        w.setBackgroundColor_(A.NSColor.clearColor())
        w.setHasShadow_(True)
        w.setFloatingPanel_(True)
        w.setHidesOnDeactivate_(False)
        w.setCanHide_(False)
        w.setExcludedFromWindowsMenu_(True)
        w.setAnimationBehavior_(A.NSWindowAnimationBehaviorNone)
        w.setLevel_(A.NSStatusWindowLevel-1)
        w.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 A.NSWindowCollectionBehaviorFullScreenAuxiliary |
                                 A.NSWindowCollectionBehaviorCanJoinAllApplications |
                                 A.NSWindowCollectionBehaviorIgnoresCycle)
        body = self.body = w.contentView()
        body.setWantsLayer_(True)
        layer = body.layer()
        layer.setBackgroundColor_(color('101A28').CGColor())
        layer.setCornerRadius_(HEIGHT/2)
        layer.setBorderWidth_(1)
        layer.setBorderColor_(color('35465B').CGColor())
        self.logo = self.button('details', '101A28', '68E5C6')
        self.logo.setImage_(symbol('paperplane.fill', 17))
        self.logo.setFrame_(A.NSMakeRect(6, 6, 32, 32))
        self.wave = deque([0.]*7, maxlen=7)
        self.phase = None
        self.title = self.label(22, 13, 'F5F9FF')
        self.detail = self.label(7, 10, 'A9C0D5')
        self.start = self.button('start', '68E5C6', '092A27')
        self.mic = self.button('mic', '2B3C50', 'F2F7FC')
        self.stop = self.button('end', 'FFB1A5', '491D1A')

    def label(self, y, size, ink):
        label = A.NSTextField.labelWithString_('')
        label.setFrame_(A.NSMakeRect(41, y, 110, 16))
        label.setFont_(A.NSFont.systemFontOfSize_weight_(size, A.NSFontWeightSemibold))
        label.setTextColor_(color(ink))
        label.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
        self.body.addSubview_(label)
        return label

    def button(self, name, bg, fg):
        b = GPControlButton.alloc().initWithFrame_(A.NSMakeRect(0, 0, 32, 32))
        b.setButtonType_(A.NSButtonTypeMomentaryChange)
        b.setBordered_(False)
        b.setTitle_('')
        b.setContentTintColor_(color(fg))
        b.setIdentifier_(name)
        b.setTarget_(self.target)
        b.setAction_('selectAction:')
        b.setWantsLayer_(True)
        b.layer().setCornerRadius_(16)
        b.layer().setBackgroundColor_(color(bg).CGColor())
        self.body.addSubview_(b)
        return b

    @staticmethod
    def set_button(button, text, icon, x, width, fg, tip):
        button.setHidden_(not bool(text))
        if not text:
            return
        button.setFrame_(A.NSMakeRect(x, 6, width, 32))
        button.setImage_(symbol(icon, 11))
        button.setImagePosition_(A.NSImageLeading)
        button.setImageHugsTitle_(True)
        attrs = {A.NSFontAttributeName: A.NSFont.boldSystemFontOfSize_(12),
                 A.NSForegroundColorAttributeName: color(fg)}
        button.setAttributedTitle_(A.NSAttributedString.alloc().initWithString_attributes_(' '+text, attrs))
        button.setToolTip_(tip)
        button.setAccessibilityLabel_(tip)

    def animate(self, panel, s):
        phase = 'done' if s.title == 'Done' else 'idle'
        if getattr(panel, 'command', False) is True and s.primary == 'Cancel':
            phase = s.title if s.title in ('Listening', 'Speaking') else 'thinking'
        if phase != self.phase:
            self.wave = deque([0.]*7, maxlen=7)
            self.phase = phase
            if phase in ('idle', 'done'):
                self.logo.setImage_(symbol('checkmark.circle.fill' if phase == 'done' else 'paperplane.fill', 17))
        if phase in ('idle', 'done'):
            return
        image = A.NSImage.alloc().initWithSize_(A.NSMakeSize(26, 26))
        image.lockFocus()
        try:
            color('68E5C6').setFill()
            if phase == 'thinking':
                radius = 5 + 2*math.sin(time.monotonic()*5)
                A.NSBezierPath.bezierPathWithOvalInRect_(
                    A.NSMakeRect(13-radius, 13-radius, 2*radius, 2*radius)).fill()
            else:
                source = panel.source
                level = 0
                if source:
                    level = source.mic.level if phase == 'Listening' else source.speaker.meter[1]
                self.wave.append(min(1., math.sqrt(max(0., level)*4)))
                for i, amplitude in enumerate(self.wave):
                    h = 3 + 18*amplitude
                    A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                        A.NSMakeRect(1.5+3.4*i, 13-h/2, 2.5, h), 1.2, 1.2).fill()
        finally:
            image.unlockFocus()
        self.logo.setImage_(image)

    def update(self, s, visible, disclosure):
        idle = s.primary == 'Start'
        left = 112 if idle else 152
        if s.question or s.query:
            left += min(420 if s.question else 340, max(0,visible[2]-400))
        right = left + (116 if s.mic else 0)
        width = right + (80 if idle else 114 if s.primary else 0) + 6
        frame = placement(visible, width, self.position)
        if frame != self.frame:
            self.window.setFrame_display_(A.NSMakeRect(*frame), True)
            self.frame = frame
        if self.last != (s, disclosure):
            self.last = (s, disclosure)
            self.title.setFrame_(A.NSMakeRect(41,22,max(68,left-44),16))
            self.title.setStringValue_(s.question or ('Search · '+s.query if s.query else s.title))
            self.title.setToolTip_(s.question or s.query or s.title)
            self.detail.setFrame_(A.NSMakeRect(41,7,max(68,left-44),16))
            self.detail.setStringValue_(s.detail + (' · Say yes or no' if s.question else ''))
            self.title.setTextColor_(color('FFCA84' if s.title == 'Mic muted' else 'F5F9FF'))
            self.detail.setTextColor_(color('FFACA1' if 'REC' in s.detail or 'alert' in s.detail else 'A9C0D5'))
            tip = 'GlidePilot Settings' if idle else 'GlidePilot session details'
            self.logo.setToolTip_(tip)
            self.logo.setAccessibilityLabel_(tip)
            self.set_button(self.start, s.primary if idle else '', 'play.fill', left, 80,
                            '092A27', 'Start sharing · '+s.title+' · '+disclosure)
            muted = s.mic == 'Unmute mic'
            self.set_button(self.mic, s.mic, 'mic.slash.fill' if muted else 'mic.fill',
                            left, 111, 'FFCA84' if muted else 'F2F7FC',
                            s.mic + (' · Sharing continues' if not muted else ''))
            self.set_button(self.stop, '' if idle else s.primary,
                            'gearshape.fill' if s.primary=='Show' else 'stop.fill', right, 114,
                            '491D1A', s.primary)
        if not self.window.isVisible():
            self.window.orderFrontRegardless()


class ConsentPanel:
    """A review click must leave the target app and its edit focus in place."""
    button = Controls.button

    def __init__(self, title, detail, allow):
        self.target = GPMenuTarget.alloc().init()
        self.target.pending = deque()
        self.target.session = None
        x,y,w,h = bounds(A.NSScreen.mainScreen().visibleFrame())
        width = min(520, w-24)
        caption = A.NSTextField.wrappingLabelWithString_(detail)
        caption.setFont_(A.NSFont.systemFontOfSize_(14))
        caption.setTextColor_(color('F5F9FF'))
        caption.setMaximumNumberOfLines_(0)
        caption.setLineBreakMode_(A.NSLineBreakByCharWrapping)
        lines = caption.cell().cellSizeForBounds_(A.NSMakeRect(0,0,width-36,2000))
        height = max(142,math.ceil(lines.height)+107)
        if width < 390 or height > h-90:
            raise ValueError('Review does not fit on this display')
        frame = A.NSMakeRect(x+(w-width)/2,y+h-height-70,width,height)
        mask = A.NSWindowStyleMaskNonactivatingPanel | A.NSWindowStyleMaskBorderless
        panel = self.window = GPControlPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, mask, A.NSBackingStoreBuffered, False)
        panel.setReleasedWhenClosed_(False)
        panel.setHidesOnDeactivate_(False)
        panel.setFloatingPanel_(True)
        panel.setLevel_(A.NSStatusWindowLevel-1)
        panel.setAnimationBehavior_(A.NSWindowAnimationBehaviorNone)
        panel.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                     A.NSWindowCollectionBehaviorFullScreenAuxiliary)
        panel.setBackgroundColor_(color('101A28'))
        panel.setHasShadow_(True)
        self.body = panel.contentView()
        heading = A.NSTextField.labelWithString_(title)
        heading.setFrame_(A.NSMakeRect(16,height-35,width-32,22))
        heading.setTextColor_(color('68E5C6'))
        heading.setFont_(A.NSFont.systemFontOfSize_weight_(14,A.NSFontWeightSemibold))
        caption.setFrame_(A.NSMakeRect(18,57,width-36,height-98))
        self.body.addSubview_(heading)
        self.body.addSubview_(caption)
        for name, text, bg, fg, left in (
                ('deny','Cancel','2B3C50','F5F9FF',16),
                ('allow',allow,'68E5C6','092A27',width-154)):
            button = self.button(name,bg,fg)
            button.setTitle_(text)
            button.setFrame_(A.NSMakeRect(left,12,138,32))
        panel.orderFrontRegardless()

    def poll(self):
        if self.target.pending:
            return self.target.pending.popleft()[0]=='allow'

    def close(self):
        self.window.orderOut_(None)
        self.window.close()


class MenuBar:
    previous = None  # The app to return the keyboard to.

    def __init__(self, pilot):
        self.pilot = pilot
        self.p = pilot.stream
        self.root = pilot.root
        self.target = target = GPMenuTarget.alloc().init()
        target.pending = deque()
        target.tracking = False
        target.session = target.menu_session = None
        self.item = self.controls = self.timer = None
        self.menu_key = self.visible = None
        self.check_display = 0
        self.restart_after = 0
        self.commands = None
        self.full = local_flags.enabled(FULL_APP)
        self.save_failed = False
        try:
            self.controls = Controls(target)
            self.item = A.NSStatusBar.systemStatusBar().statusItemWithLength_(A.NSVariableStatusItemLength)
            button = self.item.button()
            button.setImage_(symbol('paperplane.fill', 15))
            button.setAccessibilityLabel_('GlidePilot')
            self.apply_mode()
            try:
                from command_shortcut import LiveShortcut
                self.commands = LiveShortcut(self)
                diagnostics.current('command.ready', enabled=self.commands.shortcut.name!='Off',
                                    count=sum(int(field.saved) for field in
                                        (self.p.provider.openai_field, self.p.provider.anthropic_field)))
            except Exception as exc:
                diagnostics.current('ui.exception', exc=exc)
            self.tick(initial=True)
        except Exception:
            self.close()
            raise

    def close(self):
        if getattr(self, 'commands', None):
            self.commands.close()
            self.commands = None
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.controls:
            self.controls.window.close()
        if self.item:
            A.NSStatusBar.systemStatusBar().removeStatusItem_(self.item)
            self.item = None

    def remember_front(self):
        app = A.NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is not None and app.processIdentifier() != os.getpid():
            self.previous = app

    def show(self):
        self.remember_front()
        self.p.restore_controls('menu')

    def withdraw(self):
        """Hide the window without leaving the keyboard in an app that has none."""
        self.root.withdraw()
        app = A.NSApplication.sharedApplication()
        previous = self.previous
        if app.isActive() and previous is not None and not previous.isTerminated():
            app.yieldActivationToApplication_(previous)
            previous.activateWithOptions_(0)

    def dock_icon(self, visible):
        app = A.NSApplication.sharedApplication()
        policy = A.NSApplicationActivationPolicyRegular if visible else A.NSApplicationActivationPolicyAccessory
        if app.activationPolicy() != policy:
            app.setActivationPolicy_(policy)

    def apply_mode(self):
        if self.full:
            self.controls.window.orderOut_(None)
            self.dock_icon(True)
            self.show()
        else:
            p = self.p
            # Do not bury a pending decision or an unsaved editor.
            if not (p.review or (p.agent and p.agent.review) or p.page is p.editor):
                self.withdraw()
            self.dock_icon(False)

    def choose_mode(self, full):
        if full != self.full or self.save_failed:
            self.full = full
            try:
                local_flags.save(FULL_APP, full)
                self.save_failed = False
            except OSError:
                self.save_failed = True
        self.apply_mode()

    def dismiss(self):
        p = self.p
        if self.full:
            self.choose_mode(False)
        if p.agent:
            if p.agent.review:
                p.agent.answer(False)
        elif p.stop:
            p.answer_review(False)
        elif p.page is p.editor:
            # Keep unsaved edits available when Settings reopens.
            self.withdraw()
            return
        else:
            p.switch(p.home)
        self.withdraw()

    def start(self, local=False, *, command=False):
        p = self.p
        if p.stop or p.agent or p.typing_cancel or time.monotonic() < self.restart_after:
            return
        if p.page not in (p.home, p.settings):
            self.show()
            return
        p.switch(p.home)
        if command:
            # Draw feedback before synchronous device and settings checks. A
            # queued Cancel still goes through the session token check.
            if not self.full and self.visible:
                mode = 'Control' if p.actions.get() else 'View only'
                self.controls.update(State('Starting…', mode, 'Cancel'), self.visible, 'Quick Command')
                self.controls.window.displayIfNeeded()
            p.start(False, command=True)
        else:
            p.start(False, local=local)
        if not p.stop:
            self.show()

    def perform(self, key, token):
        """One failed action must not remove the controls or fail silently."""
        p = self.p
        notice, problem = p.notice, p.problem
        p.problem = False
        try:
            self.dispatch(key, token)
        except Exception as exc:
            diagnostics.current('ui.exception', exc=exc)
            p.notice_text('That menu action did not finish. Check it here.', True)
        if not self.item:
            return  # Quit.
        if not p.problem:
            if p.notice == notice:
                p.problem = problem
        elif not self.full and not p.stop and not self.root.winfo_ismapped():
            # Notices are only visible in the window.
            self.show()

    def dispatch(self, key, token):
        p = self.p
        if key == 'quit':
            self.pilot.close()
            return
        if key in ('full', 'overlay'):
            self.choose_mode(key == 'full')
            return
        if key == 'clear':
            self.pilot.overlay.clear()
            return
        if token is not session_token(p):
            return  # Never replay a menu action in a later session.
        if key=='sources':
            import public_lookup
            public_lookup.details(p)
            return
        if key.startswith('quick') and self.commands and not token:
            self.commands.dispatch(key)
            return
        if key == 'goals' and not token:
            p.proactive.show()
            self.show()
        elif key == 'disarm':
            p.proactive.cancel()
            if p.page is p.proactive.frame and not running(p):p.proactive.show()
            p.hint()
        elif key == 'end':
            if p.stop or p.agent or running(p) or listening(p):
                p.end()
            elif p.typing_cancel:
                p.switch(p.home)
            else:
                self.show()
        elif key == 'mic' and p.stop:
            p.toggle_mic()
        elif key == 'stopClip':
            p.agent.end_clip() if p.agent else p.stop_clip()
        elif key == 'details':
            if not token and p.page is p.home:
                p.switch(p.settings)
            self.show()
        elif key == 'spoken' and not p.agent:
            p.toggle_spoken()
        elif key.startswith('position:'):
            self.controls.position = key.split(':')[1]
        elif key == 'start' or key == 'local':
            self.start(key == 'local')
        elif not token and p.page in (p.home, p.settings):
            if key == 'control':
                p.toggle_actions()
            elif key == 'options':
                p.switch(p.home)
                self.show()
            elif key == 'refresh':
                p.devices(refresh=True)
            elif key.startswith('device:'):
                p.mic.current(int(key.split(':')[1]))
                p.hint()
            elif key.startswith('provider:'):
                p.provider.select(key == 'provider:claude')
            elif key.startswith('model:'):
                p.choose_model(key.split(':')[1])
            elif key.startswith('limit:'):
                p.set_limit(int(key.split(':')[1]))
            elif key.startswith('corner:'):
                p.demo_corner.set(key.split(':')[1])
                p.move_demo()
            elif key in ('mcp', 'demoTest', 'typing', 'memory', 'instructions'):
                p.switch(p.home)
                self.show()
                {'mcp': p.start_agent, 'demoTest': p.test_demo, 'typing': p.test_codex,
                 'memory': p.review_memory, 'instructions': p.edit_preferences}[key]()
            elif key.startswith('toggle:'):
                p.session_menu.invoke(key.split(':', 1)[1])

    def menu(self, s, disclosure):
        p = self.p
        idle = not (p.agent or p.stop or p.typing_cancel or running(p) or listening(p))
        editable = idle and p.page in (p.home, p.settings)
        menu = A.NSMenu.alloc().initWithTitle_('GlidePilot')
        menu.setAutoenablesItems_(False)
        menu.setDelegate_(self.target)

        def add(label, key='', checked=False, enabled=True, parent=menu):
            item = A.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                label, 'selectAction:' if key else None, '')
            if key:
                item.setTarget_(self.target)
                item.setIdentifier_(key)
            item.setEnabled_(bool(key and enabled))
            if checked:
                item.setState_(A.NSControlStateValueOn)
            parent.addItem_(item)
            return item

        def group(title):
            item = add(title)
            item.setEnabled_(True)
            child = A.NSMenu.alloc().initWithTitle_(title)
            child.setAutoenablesItems_(False)
            item.setSubmenu_(child)
            return child

        def line():
            menu.addItem_(A.NSMenuItem.separatorItem())

        add('GlidePilot  ·  '+s.title+'  ·  '+s.detail)
        if getattr(p,'latest_finding',None):
            add('Last research and sources…','sources')
        if editable and self.commands:
            import command_shortcut as keys
            ctrl = self.commands
            options = group('Quick Command settings')
            if ctrl.warning:
                add(ctrl.warning, parent=options)
            for name in keys.CHOICES:
                add(name,'quickKey:'+name,ctrl.shortcut.name==name,parent=options)
            options.addItem_(A.NSMenuItem.separatorItem())
            follow = not local_flags.enabled(keys.NO_FOLLOWUPS)
            add('Remember follow-ups for 5 minutes', 'quickFollow', follow, parent=options)
            add('Forget last commands', 'quickForget', enabled=follow, parent=options)
            allowed = local_flags.enabled(keys.live_choice(*ctrl.scope()))
            if allowed:
                add('Ask before Quick Command again', 'quickReset', parent=options)
            else:
                add('First press asks before sharing', parent=options)
            add('Open at login · '+ctrl.login,'quickLogin',ctrl.login=='On',ctrl.login!='Unavailable',options)
        if editable:
            add(disclosure)
            shortcut = self.commands.shortcut.name if self.commands else 'Off'
            suffix = '    '+shortcut if shortcut != 'Off' else ''
            if self.commands:
                add('Quick voice command'+suffix, 'quickRun')
            add('Start sharing · '+s.title, 'start')
        elif not idle:
            if s.mic:
                add(s.mic, 'mic')
            if s.primary:
                add(s.primary, 'end')
            if p.clip_name or (p.agent and p.agent.clip):
                add('Stop recording', 'stopClip')
        if p.stop:
            add(p.clock['text']+'   '+p.cost['text'])
        if not p.agent and not p.typing_cancel and p.can_toggle_spoken():
            add('Spoken responses', 'spoken', p.spoken.get())
        if editable:
            add('Control my Mac', 'control', p.actions.get())
        if idle and p.page is not p.editor:
            add('Proactive Mode…', 'goals')
        if p.proactive.full:
            add('Turn off full autonomy', 'disarm')
        add('Clear annotations', 'clear')
        line()
        if editable:
            providers = group('Action AI')
            add('OpenAI only', 'provider:openai', not p.provider.claude, parent=providers)
            add('OpenAI + Claude', 'provider:claude', p.provider.claude, parent=providers)
            providers.addItem_(A.NSMenuItem.separatorItem())
            choices = action_provider.MODELS if p.provider.claude else {
                k: action_models.LABELS[k] for k in action_models.MENU_CHOICES}
            for k, label in choices.items():
                add(label, 'model:'+k, p.backend.get()==k, parent=providers)
            devices = group('Microphone')
            for i, label in enumerate(p.mic.values):
                add(label, 'device:'+str(i), p.mic.current()==i, parent=devices)
            add('Refresh devices', 'refresh', parent=devices)
            limits = group('Session length')
            for value, label in TIME_OPTIONS.items():
                add(label, 'limit:'+str(value), value==p.minutes.get(), parent=limits)
            add('Start Local Navigation', 'local', enabled=p.actions.get())
            add('MCP Server…', 'mcp')
            more = group('Tools and preferences')
            add('Custom instructions…', 'instructions', parent=more)
            add('Memory…', 'memory', parent=more)
            for label, var in ((demo_panel.MENU, p.demo_on), ('Detailed local logs', p.detailed),
                               (live_cost.ALERT_MENU, p.spend_alert), (quick_decisions.MENU, p.quick),
                               (CHAT_MENU, p.model_chat)):
                add(label, 'toggle:'+label, var.get(),
                    p.session_menu.entrycget(label, 'state')!='disabled', more)
            for pos in demo_panel.CORNERS:
                add('Demo · '+pos, 'corner:'+pos, p.demo_corner.get()==pos, parent=more)
            add(demo_panel.TEST, 'demoTest', parent=more)
            add(codex_test.MENU, 'typing', parent=more)
            add('Session options…', 'options')
        add('Settings…' if idle else 'Session details…', 'details')
        line()
        add('Full app', 'full', self.full)
        add('Overlay only', 'overlay', not self.full)
        if self.save_failed:
            add('Could not save this view for next launch')
        if not self.full:
            positions = group('Overlay position')
            for pos in POSITIONS:
                add(pos, 'position:'+pos, self.controls.position==pos, parent=positions)
        line()
        add('Quit GlidePilot', 'quit')
        return menu

    def tick(self, initial=False):
        self.timer = None
        try:
            p = self.p
            while self.target.pending:
                self.perform(*self.target.pending.popleft())
                if not self.item:
                    return
            token = session_token(p)
            if self.target.session is not None and token is None:
                self.restart_after = time.monotonic()+0.5
            if getattr(self, 'commands', None) and self.commands.shortcut.events:
                try:
                    self.commands.pump()
                except Exception as exc:
                    diagnostics.current('ui.exception', exc=exc)
                    p.notice_text('Quick Command failed. Check the Live controls.', True)
                    self.show()
                token = session_token(p)
            self.target.session = token
            s = state(p)
            if time.monotonic() >= self.check_display:
                # The list can be empty while displays sleep or reconnect.
                recent = getattr(p, 'recent', None)
                if recent and recent.rows:
                    from proactive_actions import unlocked
                    recent.expire()
                    if not unlocked():
                        recent.clear()
                screens = A.NSScreen.screens()
                if screens:
                    self.visible = bounds(screens[0].visibleFrame())
                self.remember_front()
                self.check_display = time.monotonic()+1
            providers = 'OpenAI + Claude' if p.provider.claude else 'OpenAI'
            disclosure = providers+' · All displays + mic · Paid'
            if not self.full and self.visible:
                self.controls.update(s, self.visible, disclosure)
                self.controls.animate(p, s)
            key = (s, token, p.proactive.full, self.full, self.save_failed, p.page, p.clip_name, p.agent and p.agent.clip, p.spoken.get(), p.provider.claude,
                   p.backend.get(), p.minutes.get(), p.mic.current(), tuple(p.mic.values),
                   p.demo_on.get(), p.demo_corner.get(), p.detailed.get(), p.spend_alert.get(),
                   p.quick.get(), p.model_chat.get(), self.controls.position,
                   p.clock['text'], p.cost['text'],getattr(p,'latest_finding',None))
            if key != self.menu_key and not self.target.tracking:
                self.target.menu_session = token
                self.item.setMenu_(self.menu(s, disclosure))
                self.item.button().setToolTip_('GlidePilot · '+s.title+' · '+s.detail)
                self.menu_key = key
        except Exception as exc:
            if initial:
                raise
            diagnostics.current('ui.exception', exc=exc)
            # A broken status item must never leave a hidden, running session.
            self.full = True
            self.apply_mode()
            self.close()
            self.pilot.bar = None
            self.root.protocol('WM_DELETE_WINDOW', self.pilot.close)
            self.root.unbind('<Command-w>')
            self.p.notice_text('Menu bar unavailable. Using window controls.', True)
            return
        if self.item:
            self.timer = self.root.after(80, self.tick)
