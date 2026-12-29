"""Register only a chosen key combination. No keyboard monitoring or input taps."""
import ctypes as C
from collections import deque
import os
import tempfile
import time

import host

CHOICES = {'⌃⌥Space': (49, 0x1800), '⌘⇧G': (5, 0x300), '⌃⌥G': (5, 0x1800), 'Off': None}
DEFAULT = next(iter(CHOICES))
FILE = host.DATA/'command-shortcut.txt'
NO_FOLLOWUPS = host.DATA/'no-command-followups.txt'
CARBON = '/System/Library/Frameworks/Carbon.framework/Carbon'
U, P = C.c_uint32, C.c_void_p
SIGNATURE = int.from_bytes(b'GPQK', 'big')
KEYBOARD = int.from_bytes(b'keyb', 'big')
CALLBACK = C.CFUNCTYPE(C.c_int32, P, P, P)


class Pair(C.Structure):
    _fields_ = [('a', U), ('b', U)]


def read():
    try:
        if FILE.is_symlink():
            return 'Off'
        with FILE.open() as src:
            name = src.read(64).strip()
        return name if name in CHOICES else 'Off'
    except FileNotFoundError:
        return DEFAULT
    except (OSError, UnicodeError):
        return 'Off'


def save(name):
    FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=FILE.parent, delete=False) as f:
        try:
            f.write(name+'\n')
            f.close()
            os.replace(f.name, FILE)
        finally:
            if os.path.exists(f.name):
                os.unlink(f.name)


class Shortcut:
    def __init__(self):
        self.events = deque()
        self.name = 'Off'
        self.handle = P()
        self.handler = P()
        c = self.lib = C.CDLL(CARBON)
        c.GetApplicationEventTarget.restype = P
        self.target = P(c.GetApplicationEventTarget())
        c.RegisterEventHotKey.argtypes = [U, U, Pair, P, U, C.POINTER(P)]
        c.GetEventKind.argtypes = [P]
        c.GetEventParameter.argtypes = [P, U, U, P, U, P, P]
        kinds = (Pair*2)(Pair(KEYBOARD, 5), Pair(KEYBOARD, 6))

        @CALLBACK
        def handler(_, event, user):
            uid = Pair()
            if (c.GetEventParameter(event, 0x2d2d2d2d, 0x686b6964, None, 8, None, C.byref(uid))
                    or uid.a != SIGNATURE or uid.b != 1):
                return -9874
            self.events.append((c.GetEventKind(event) == 5, time.monotonic()))
            return 0
        self.callback = handler
        if c.InstallEventHandler(self.target, handler, 2, kinds, None, C.byref(self.handler)):
            raise RuntimeError('Cannot register command handler.')

    def choose(self, name, *, persist=True):
        choice = CHOICES[name]
        if self.name == name:
            if persist:
                save(name)
            return
        handle = P()
        if choice and self.lib.RegisterEventHotKey(*choice, Pair(SIGNATURE,1), self.target, 0, C.byref(handle)):
            raise RuntimeError('Shortcut already in use.')
        try:
            if persist:
                save(name)
        except Exception:
            if handle:
                self.lib.UnregisterEventHotKey(handle)
            raise
        if self.handle:
            self.lib.UnregisterEventHotKey(self.handle)
        self.handle, self.name = handle, name
        self.events.clear()

    def close(self):
        if self.handle:
            self.lib.UnregisterEventHotKey(self.handle)
            self.handle = P()
        if self.handler:
            self.lib.RemoveEventHandler(self.handler)
            self.handler = P()


def login(change=False):
    import objc
    from Foundation import NSBundle
    if NSBundle.mainBundle().bundleIdentifier() != 'local.glidepilot.optic':
        return 'Unavailable'
    C.CDLL('/System/Library/Frameworks/ServiceManagement.framework/ServiceManagement')
    service = objc.lookUpClass('SMAppService').mainAppService()
    if change:
        method = service.unregisterAndReturnError_ if service.status() == 1 else service.registerAndReturnError_
        result = method(None)
        if not (result[0] if isinstance(result, tuple) else result) and service.status() != 2:
            raise RuntimeError('Check Login Items in System Settings.')
    return {0:'Off', 1:'On', 2:'Needs approval'}.get(service.status(), 'Unavailable')


def live_choice(control, claude):
    """Build 101's audio-clip preference never authorizes a Live screen share."""
    mode = 'control' if control else 'view'
    provider = 'claude' if claude else 'openai'
    return host.DATA/f'command-live-{mode}-{provider}.txt'


def confirm_live(name, control, claude):
    import AppKit as A
    alert = A.NSAlert.alloc().init()
    alert.setMessageText_('Enable paid Quick Command?')
    alert.setInformativeText_(
        'Paid sharing starts on tap. OpenAI receives live audio, all displays and enabled context. After a pause, the microphone closes before tools can run. ' +
        ('Claude receives delegated requests, recent speech, screenshots and enabled context. '
         if claude else '') +
        ('Control my Mac is on. GlidePilot can operate your apps.' if control else
         'View only. GlidePilot can explain and draw without operating your Mac.') +
        'On follow-ups, enabled providers can receive up to three recent requests and replies in this window for five minutes. '
        'Change this under Quick Command settings.'
        '\n\nSharing ends after the reply. This saves one-tap commands for this mode and provider. Press the shortcut again '
        'to cancel. Change this in Quick Command settings.')
    alert.addButtonWithTitle_('Enable and listen')
    alert.addButtonWithTitle_('Cancel').setKeyEquivalent_('\x1b')
    alert.window().setLevel_(A.NSStatusWindowLevel)
    return alert.runModal() == A.NSAlertFirstButtonReturn


class LiveShortcut:
    """Run one spoken command or stop current sharing."""
    def __init__(self, bar):
        self.bar = bar
        self.shortcut = Shortcut()
        self.held = False
        self.warning = ''
        try:
            self.shortcut.choose(read(), persist=False)
        except RuntimeError:
            self.warning = 'Shortcut busy · choose another'
        try:
            self.login = login()
        except Exception:
            self.login = 'Unavailable'

    def close(self):
        self.shortcut.close()

    def scope(self):
        p = self.bar.p
        return bool(p.actions.get()), bool(p.provider.claude)

    def dispatch(self, key):
        import local_flags
        if key == 'quickRun':
            self.toggle()
        elif key == 'quickLogin':
            self.login = login(True)
        elif key in ('quickForget', 'quickFollow'):
            self.bar.p.recent.clear()
            if key == 'quickFollow':
                local_flags.save(NO_FOLLOWUPS, not local_flags.enabled(NO_FOLLOWUPS))
        elif key == 'quickReset':
            self.bar.p.recent.clear()
            local_flags.save(live_choice(*self.scope()), False)
        elif key.startswith('quickKey:'):
            self.shortcut.choose(key.split(':', 1)[1])
            self.held = False
            self.warning = ''
        self.bar.menu_key = None

    def can_start(self):
        from proactive_actions import unlocked
        p = self.bar.p
        return (p.page in (p.home, p.settings) and not self.bar.target.tracking
                and not (p.stop or p.agent or p.typing_cancel or p.proactive.running
                         or p.proactive.listener or p.provider.testing or p.win.grab_current())
                and time.monotonic() >= self.bar.restart_after and unlocked())

    def toggle(self):
        import local_flags
        p = self.bar.p
        if p.stop:
            # Stop even if connecting, muted, awaiting review or in the full app.
            if not (p.testing or p.local or p.goals_only or p.stop.is_set()):
                p.end()
            return
        if not self.can_start():
            return
        scope = self.scope()
        path = live_choice(*scope)
        if not local_flags.enabled(path):
            try:
                if not confirm_live(self.shortcut.name, *scope):
                    return
            finally:
                # A key pressed in the disclosure must never start another call.
                self.shortcut.events.clear()
                self.held = False
            if not self.can_start() or self.scope() != scope:
                return
            local_flags.save(path, True)
            self.bar.menu_key = None
        self.bar.start(command=True)

    def pump(self):
        events = self.shortcut.events
        while events:
            pressed, stamp = events.popleft()
            if not pressed:
                self.held = False
                continue
            if self.held:
                continue
            self.held = True
            if self.shortcut.name == 'Off':
                continue
            # After a UI stall or session teardown, never turn an old stop into a start.
            if not self.bar.p.stop and (stamp < self.bar.restart_after or time.monotonic()-stamp > 1):
                continue
            self.toggle()
