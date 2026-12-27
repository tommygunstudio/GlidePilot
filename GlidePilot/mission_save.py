"""Read-only evidence for a named TextEdit save. Never send the path or document."""
import hashlib
import os
from pathlib import Path
import re
import stat
from urllib.parse import unquote, urlsplit

from keyboard_sequence import editable, field_value
from window_index import attribute, pending_sheet

LIMIT = 1024 * 1024


def requested(objective):
    return bool(re.search(r'\btext\s?edit\b', objective, re.I)
                and re.search(r'\b(save|saved|saving|cmd\+s|command\+s)\b', objective, re.I)
                and re.search(r'\.(rtf|txt)\b', objective, re.I))


def focused(driver, objective):
    pid, _ = driver.foreground()
    if not pid or not driver.input_allowed(pid):
        return
    app = driver.running.runningApplicationWithProcessIdentifier_(pid)
    if not app or app.bundleIdentifier() != 'com.apple.TextEdit':
        return
    ax = driver.ax
    win = attribute(ax, ax.AXUIElementCreateApplication(pid), 'AXFocusedWindow')
    if not win or pending_sheet(ax, win) or attribute(ax, win, 'AXEdited'):
        return
    url = urlsplit(str(attribute(ax, win, 'AXDocument') or ''))
    if url.scheme != 'file' or url.netloc not in ('', 'localhost') or url.query or url.fragment:
        return
    path = Path(unquote(url.path, errors='strict'))
    if (not path.is_absolute() or '..' in path.parts or path.suffix.lower() not in ('.txt','.rtf')
            or not re.search(r'(?<![\w.-])'+re.escape(path.name)+r'(?![\w-]|\.\w)', objective, re.I)):
        return
    field = editable(driver, pid)
    if (field is None or attribute(ax, field, 'AXRole') != 'AXTextArea'
            or attribute(ax, field, 'AXWindow') != win):
        return
    value = field_value(driver, field)
    if isinstance(value, str) and len(value) <= LIMIT:
        return pid, driver.front_window(pid)[0], path, str(value)


def saved_text(path):
    # Read only a bounded regular file already open in TextEdit. No model paths.
    with os.fdopen(os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),'rb') as fp:
        info = os.fstat(fp.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > LIMIT:
            return
        raw = fp.read(LIMIT+1)
        if len(raw) != info.st_size or not os.path.samestat(info, path.stat(follow_symlinks=False)):
            return
    if path.suffix.lower() == '.txt':
        return raw.decode('utf-8-sig').replace('\r\n','\n')
    if not raw.startswith(b'{\\rtf'):
        return
    from AppKit import NSAttributedString, NSData
    value, _ = NSAttributedString.alloc().initWithRTF_documentAttributes_(
        NSData.dataWithBytes_length_(raw, len(raw)), None)
    if value is not None:
        return str(value.string())


def proof(driver, objective):
    """An ephemeral comparison token, kept only on the local worker."""
    try:
        before = focused(driver, objective)
        if not before:
            return
        pid, window, path, text = before
        if saved_text(path) == text and focused(driver, objective) == before:
            return pid, window, path, hashlib.sha256(text.encode()).digest()
    except Exception:
        # AX, Cocoa parsing and filesystem errors must never become evidence.
        return
