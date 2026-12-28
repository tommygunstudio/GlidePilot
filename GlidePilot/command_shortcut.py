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
