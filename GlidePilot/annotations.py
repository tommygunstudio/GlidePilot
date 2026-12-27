"""Mac guidance. Workers locate targets once. Only the UI owns persistent panels."""
from dataclasses import dataclass, field
from concurrent.futures import Future
from collections.abc import Callable
import re
import time
import annotation_image
import guide_bounds
import guide_cards
import walkthrough

from core import Action
from desktop import contains
from display_map import DesktopMap, pointer, stable
import visual_loop as visual

SHOW = ('show_circle', 'show_arrow', 'show_label')
CLEAR = 'clear_annotations'
REPLACE = {kind.replace('show_', 'replace_'):kind for kind in (*SHOW,'show_drawing',*guide_cards.KINDS,walkthrough.KIND)}
KINDS = (*SHOW, 'show_drawing', *guide_cards.KINDS, walkthrough.KIND, *REPLACE, CLEAR)
GUIDE = (
    ' Use show_* to add ink, including “also”, “too” and new targets. '
    'For an explicit correction like “actually circle it instead”, use replace_circle in ONE call. '
    'replace_arrow, replace_label and replace_drawing work the same way. These replace only the last '
    'mark from this session, or draw if the earlier mark never landed. Never clear all for a correction. '
    'For show_circle or replace_circle, aim x,y at the center of the whole control. '
    'In text give "box W H" with the full target width and height as integers in the same 0–1000 image units, '
    'then an optional short label. Example "box 130 24" for a wide search field. '
    'Include both ends, icon and text. Ignore earlier mint ink when measuring. Padding is automatic. '
) + guide_cards.GUIDE + walkthrough.GUIDE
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


def circle_text(text):
    if not text.startswith('box '):
        return None, text
    match = re.fullmatch(r'box ([0-9]{1,4}) ([0-9]{1,4})(?: (.*))?',text)
    if not match:
        raise ValueError
    size = int(match[1]), int(match[2])
    if not all(1<=n<=1000 for n in size):
        raise ValueError
    return size, match[3] or ''


def validate(step):
    if step['delta']:
        raise ValueError
    if step['kind'] == CLEAR:
        if step['app'] != 'Frontmost' or step['text'] or step['x'] or step['y']:
            raise ValueError
    elif step['app'] not in ('Screen', 'Detail') or not (0 <= step['x'] <= 1000 and 0 <= step['y'] <= 1000):
        raise ValueError
    else:
        kind = REPLACE.get(step['kind'], step['kind'])
        text = step['text']
        if kind == walkthrough.KIND:
            walkthrough.parse(step)
            return
        if kind in guide_cards.KINDS:
            guide_cards.parse(kind, text)
            return
        if kind == 'show_drawing':
            strokes(text)
            return
        if kind == 'show_circle':
            _, text = circle_text(text)
        if len(text) > 48 or (kind == 'show_label' and not text.strip()):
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
    size: tuple | None = None
    card: guide_cards.Card | None = None


@dataclass
class Request:
    mark: Mark | None  # None is an explicit clear.
    valid: Callable[[], bool]
    started: float
    receipt: Future = field(default_factory=Future)
    owner: object = None
    replace_view: tuple | None = None
    replaced: bool = False
    count: int = 0
    more: tuple = ()
    deadline: float = float("inf")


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
    more = ()
    if step['kind'] != CLEAR:
        view = s.view
        if (not s.visual or not isinstance(s.did, DesktopMap) or not view
                or view.generation != s.generation or started - view.captured > MAX_AGE):
            return 'No recent display frame. Observe again before showing a target.'
        kind = REPLACE.get(step['kind'], step['kind'])
        text, size = step['text'].strip(), None
        points = walkthrough.parse(step) if kind == walkthrough.KIND else [(step['x'],step['y'],text)]
        layout = s.driver.displays()
        targets = []
        for x,y,label in points:
            located = location(s.did, layout, view, dict(step,x=x,y=y))
            if not located:
                return 'Position outside the current view or in a display gap.'
            display, pos, action = located
            target = surface(view.rows, pos, display, s.driver)
            if target is None:
                return 'Covered by GlidePilot. No annotation shown.'
            targets.append((display, pos, action, target, label))
        if len({pos for _,pos,_,_,_ in targets}) != len(targets):
            return 'Targets overlap. Observe again and select distinct locations.'
        # One new capture and one window stack for the entire walkthrough.
        fresh = s.screen.get_detail(view.crop)[0] if view.detail is not None else s.screen.get()
        rows = visual.stack(s.driver)
        if (not stable(s.did, s.driver.displays()) or s.view is not view
                or any(not same_patch(view.pixels, fresh, action)
                       or surface(rows, pos, display, s.driver) != target
                       for display,pos,action,target,_ in targets)):
            return 'The visible target changed. No annotation shown.'
        display,pos,_,target,text = targets[0]
        more = tuple(Mark(d,p,kind,label) for d,p,_,_,label in targets[1:])
        if kind == 'show_circle':
            size, text = circle_text(text)
            center, size = guide_bounds.fit(s.did, display, view, step, pos, size)
            if surface(view.rows, center, display, s.driver) == target:
                pos = center
        card = None
        if kind in guide_cards.KINDS:
            card = guide_cards.parse(kind, text)
            if card.style == 'crop':
                try:
                    card, size = guide_cards.snapshot(card, view, step, display)
                except ValueError:
                    return 'Preview too small. Observe again and select a larger visible area.'
            text = ''
        mark = Mark(display, pos, kind, text, size, card)
    if not valid():
        return 'Cancelled.'
    timeout = 4 if more else 2
    request = Request(mark, valid, started, owner=s.annotation_owner, more=more,
                      deadline=time.monotonic()+timeout,
                      replace_view=view.layers if step['kind'] in REPLACE else None)
    s.report('annotation', request)
    # Bound the UI handoff only. The Live UI handles cleanup on disconnect.
    try:
        result = request.receipt.result(timeout=timeout)
        if mark and result.startswith('Verified'):
            width, height = mark.size or (0,0)
            s.log('annotation.shown', kind=step['kind'], mark_width=width, mark_height=height,
                  replaced=request.replaced, marks=request.count)
        return result
    except TimeoutError:
        request.receipt.cancel()
        return 'Stopped. Could not confirm the annotation request.'


class Overlay:
    """Owned by Pilot across Live turns, MCP reconnects and panel changes."""
    def __init__(self, after=None):
        self.after = after
        self.groups = {}
        self.progress = ''
        self.cancel_reveal = None
        self.panels = {}
        self.owners = {}
        self.cleared_at = 0

    def clear(self):
        self.cleared_at = time.monotonic()
        if self.cancel_reveal:
            self.cancel_reveal()
        self.groups.clear()
        for panel in self.panels.values():
            panel.orderOut_(None)
            panel.close()
        self.panels.clear()
        self.owners.clear()
        visual.annotation_panels = frozenset()
        annotation_image.layers = ()

    def previous_group(self, request):
        if request.replace_view is not None and request.owner is not None:
            wid = next((k for k in reversed(self.owners) if self.owners[k] is request.owner), None)
            if wid is not None:
                return self.groups[wid]
        return ()

    def apply(self, request):
        if not request.receipt.set_running_or_notify_cancel():
            return
        try:
            if request.started < self.cleared_at or not request.valid():
                result = 'Cancelled.'
            elif request.mark is None:
                self.clear()
                result = 'Verified annotations cleared.'
            elif self.cancel_reveal:
                result = 'Stopped. A walkthrough is being drawn. Observe again.'
            elif request.replace_view is not None and request.replace_view != annotation_image.layers:
                result = 'The annotations changed. Observe again before correcting the guide.'
            else:
                previous = self.previous_group(request)
                if len(self.panels) + 1 + len(request.more) - len(previous) > MAX_MARKS:
                    result = 'Stopped. Annotation limit reached. Ask the user before clearing.'
                else:
                    self.show(request, previous)
                    return
        except Exception:
            result = 'Stopped. Could not confirm the annotation request.'
        request.receipt.set_result(result)

    def show(self, request, previous):
        """Only commit a group once every target has rendered. Roll back a partial reveal."""
        from annotation_panel import make_panel, panel_for_view
        staged = []
        before = annotation_image.layers
        layers = dict(zip(self.panels, before, strict=True))
        receipt = request.receipt

        def abort(reason='Cancelled.'):
            self.cancel_reveal = None
            self.progress = ''
            for panel in staged:
                panel.close()
            visual.annotation_panels = frozenset(self.panels)
            annotation_image.layers = before
            receipt.set_result(reason)

        def reveal(i=0, frame=0):
            if receipt.done():
                return
            try:
                if not request.valid() or time.monotonic() >= request.deadline:
                    abort()
                    return
                panel = staged[i]
                wid = ids[i]
                if animated:
                    view = panel.contentView()
                    view.fraction = (.28,.62,.87,1.)[frame]
                    view.setNeedsDisplay_(True)
                    self.progress = f'Step {i+1} of {len(ids)}'
                if frame == 0:
                    panel.orderFrontRegardless()
                if not panel.isVisible():
                    raise RuntimeError('Panel unavailable')
                layers[wid] = annotation_image.raster(panel)
                if not request.valid() or time.monotonic() >= request.deadline:
                    abort()
                    return
                if animated and (frame < 3 or i+1 < len(ids)):
                    annotation_image.layers = tuple(layers.values())
                    if frame < 3:
                        self.after(28, lambda: reveal(i,frame+1))
                    else:
                        self.after(85, lambda: reveal(i+1))
                    return
                if i+1 < len(ids):
                    reveal(i+1)
                    return
                for old in previous:
                    self.panels[old].orderOut_(None)
                    self.panels[old].close()
                    del self.panels[old], self.owners[old], self.groups[old], layers[old]
                for key, item in zip(ids,staged):
                    self.panels[key] = item
                    self.owners[key] = request.owner
                    self.groups[key] = ids
                self.cancel_reveal = None
                self.progress = ''
                annotation_image.layers = tuple(layers.values())
                visual.annotation_panels = frozenset(self.panels)
                request.count = len(self.panels)
                request.replaced = bool(previous)
                verb = 'replaced' if previous else 'shown'
                subject = f'{len(ids)}-step walkthrough' if request.more else 'annotation'
                receipt.set_result(f'Verified {subject} {verb}. No input sent. Inspect the rendered overlay in the returned view.')
            except Exception:
                abort('Stopped. Could not confirm the annotation request.')

        try:
            animated = False
            if request.more:
                from walkthrough_panel import prepare, reduce_motion
                for box, view in prepare((request.mark, *request.more), previous):
                    staged.append(panel_for_view(box,view))
                animated = self.after is not None and not reduce_motion()
            elif request.mark.card:
                staged.append(make_panel(request.mark, replacing=previous[-1] if previous else None))
            else:
                staged.append(make_panel(request.mark))
            ids = tuple(int(p.windowNumber()) for p in staged)
            visual.annotation_panels = frozenset((*self.panels, *ids))
            self.cancel_reveal = abort
            reveal()
        except Exception:
            abort('Stopped. Could not confirm the annotation request.')
