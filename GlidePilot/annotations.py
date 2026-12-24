"""Mac guidance. Workers locate targets once. Only the UI owns persistent panels."""
from dataclasses import dataclass, field
from concurrent.futures import Future
from collections.abc import Callable
import re
import time
import annotation_image

from core import Action
from desktop import contains
from display_map import DesktopMap, pointer, stable
import visual_loop as visual

SHOW = ('show_circle', 'show_arrow', 'show_label')
CLEAR = 'clear_annotations'
KINDS = (*SHOW, 'show_drawing', CLEAR)
MAX_MARKS = 16
MAX_AGE = 12


def strokes(text):
    """Small numeric path language. Never pass arbitrary SVG or code to a renderer."""
    commands = text.split()
    if not 2 <= len(commands) <= 256 or not commands[0].startswith('M'):
        raise ValueError
    result = []
    for token in commands:
        op = token[0]
        values = token[1:].split(',')
        if len(values) != {'M':2, 'L':2, 'C':6}.get(op):
            raise ValueError
        if any(not re.fullmatch(r'[0-9]{1,4}', v) or int(v)>1000 for v in values):
            raise ValueError
        result.append((op,tuple(map(int,values))))
    if not any(op != 'M' for op,_ in result):
        raise ValueError
    return tuple(result)


def validate(step):
    if step['delta']:
        raise ValueError
    if step['kind'] == CLEAR:
        if step['app'] != 'Frontmost' or step['text'] or step['x'] or step['y']:
            raise ValueError
    elif step['app'] not in ('Screen', 'Detail') or not (0 <= step['x'] <= 1000 and 0 <= step['y'] <= 1000):
        raise ValueError
    elif step['kind'] == 'show_drawing':
        strokes(step['text'])
    elif len(step['text']) > 48 or (step['kind'] == 'show_label' and not step['text'].strip()):
        raise ValueError


def location(scope, layout, view, step):
    """Use the same normalized Detail transform and Quartz points as visual input."""
    if step['app'] == 'Detail':
        if not view.crop:
            return None
        step = view.mapped(dict(step, kind='point'))
    action = Action('point', 'Locate only', 'routine', x=step['x'], y=step['y'])
    display, pos = pointer(scope, layout, action)
    if display:
        return display, pos, action


def placement(display, pos, frame, size=(360,240)):
    """Return panel frame and local target in unscaled, bottom-left AppKit points."""
    left, top, width, height = display[2]
    x, y, w, h = frame
    if (width, height) != (w, h) or w < 240 or h < 200:
        raise ValueError('Screen geometry changed')
    px, py = x + pos[0] - left, y + h - (pos[1] - top)
    pw, ph = min(w, size[0]), min(h, size[1])
    ox = max(x, min(round(px - pw/2), x + w - pw))
    oy = max(y, min(round(py - ph/2), y + h - ph))
    return (ox, oy, pw, ph), (px - ox, py - oy)


@dataclass(frozen=True)
class Mark:
    display: tuple
    pos: tuple
    kind: str
    label: str


@dataclass
class Request:
    mark: Mark | None  # None is an explicit clear.
    valid: Callable[[], bool]
    started: float
    receipt: Future = field(default_factory=Future)


def surface(rows, pos, display, driver):
    """A mark needs visible pixels, not an input-capable window."""
    target = visual.hit(rows, pos, display, driver, passive=True)
    if target is not None:
        return target
    # Capture omits our own UI. Never mark a target hidden underneath it.
    if any(pid == driver.own_pid and contains(box, pos) for pid, _, _, box in rows):
        return None
    # Quartz omits desktop elements. A real display pixel can have no row.
    return ("desktop", display[0])


def run(s, step, valid, same_patch):
    """Resolve only against the assistant's view. Never dispatch a pointer action."""
    started = time.monotonic()
    mark = None
    if step['kind'] != CLEAR:
        view = s.view
        if (not s.visual or not isinstance(s.did, DesktopMap) or not view
                or view.generation != s.generation or started - view.captured > MAX_AGE):
            return 'No recent display frame. Observe again before showing a target.'
        located = location(s.did, s.driver.displays(), view, step)
        if not located:
            return 'Position outside the current view or in a display gap.'
        display, pos, action = located
        target = surface(view.rows, pos, display, s.driver)
        if target is None:
            return 'Covered by GlidePilot. No annotation shown.'
        fresh = s.screen.get_detail(view.crop)[0] if view.detail is not None else s.screen.get()
        if (not same_patch(view.pixels, fresh, action)
                or surface(visual.stack(s.driver), pos, display, s.driver) != target
                or not stable(s.did, s.driver.displays()) or s.view is not view):
            return 'The visible target changed. No annotation shown.'
        mark = Mark(display, pos, step['kind'], step['text'].strip())
    if not valid():
        return 'Cancelled.'
    request = Request(mark, valid, started)
    s.report('annotation', request)
    # Bound the UI handoff only. The Live UI handles cleanup on disconnect.
    try:
        return request.receipt.result(timeout=2)
    except TimeoutError:
        request.receipt.cancel()
        return 'Stopped. Could not confirm the annotation request.'


class Overlay:
    """Owned by Pilot across Live turns, MCP reconnects and panel changes."""
    def __init__(self):
        self.panels = {}
        self.cleared_at = 0

    def clear(self):
        self.cleared_at = time.monotonic()
        for panel in self.panels.values():
            panel.orderOut_(None)
            panel.close()
        self.panels.clear()
        visual.annotation_panels = frozenset()
        annotation_image.layers = ()

    def apply(self, request):
        if not request.receipt.set_running_or_notify_cancel():
            return
        try:
            if request.started < self.cleared_at or not request.valid():
                result = 'Cancelled.'
            elif request.mark is None:
                self.clear()
                result = 'Verified annotations cleared.'
            elif len(self.panels) >= MAX_MARKS:
                result = 'Stopped. Annotation limit reached. Ask the user before clearing.'
            else:
                self.show(request.mark)
                result = 'Verified annotation shown. No input sent. Inspect the rendered ink in the returned view.'
        except Exception:
            result = 'Stopped. Could not confirm the annotation request.'
        request.receipt.set_result(result)

    def show(self, mark):
        from annotation_panel import make_panel
        panel = make_panel(mark)
        try:
            wid = int(panel.windowNumber())
            visual.annotation_panels = frozenset((*self.panels, wid))
            panel.orderFrontRegardless()
            if not panel.isVisible():
                raise RuntimeError('Panel unavailable')
            layer = annotation_image.raster(panel)
            self.panels[wid] = panel
            annotation_image.layers = (*annotation_image.layers, layer)
        except Exception:
            visual.annotation_panels = frozenset(self.panels)
            panel.close()
            raise
