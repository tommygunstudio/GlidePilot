"""AppKit rendering for a persistent, noninteractive guide."""
import AppKit as A

from annotations import placement, strokes
from panel_recovery import bounds


def loop(target, size, bounds):
    """A smooth pen loop. Keep the long sides clear of a field's text."""
    x, y = target
    width, height = size or (32,32)
    w, h = bounds
    left, right = max(4, x-width/2-13), min(w-4, x+width/2+13)
    bottom, top = max(4, y-height/2-11), min(h-4, y+height/2+11)
    cx, cy = (left+right)/2, (bottom+top)/2
    rx, ry = (right-left)/2, (top-bottom)/2
    # Broad corners for icons, tighter ends for long fields. A small
    # overlap on the top stroke gives a hand-drawn finish without jitter.
    r = min(rx, ry, 38)
    path = A.NSBezierPath.bezierPath()
    path.moveToPoint_((cx+.37*rx,top-2))
    def curve(a,b,end):
        path.curveToPoint_controlPoint1_controlPoint2_(end,a,b)
    curve((cx-.12*rx,top+.6),(left+.72*r,top+.4),(left+.29*r,top-.28*r))
    curve((left-.13*r,top-.57*r),(left+.02*r,bottom+.59*r),(left+.35*r,bottom+.28*r))
    curve((left+.61*r,bottom-.03*r),(cx-.22*rx,bottom),(cx,bottom+.03*r))
    curve((cx+.27*rx,bottom+.06*r),(right-.58*r,bottom+.01*r),(right-.25*r,bottom+.33*r))
    curve((right+.08*r,bottom+.65*r),(right+.07*r,top-.61*r),(right-.27*r,top-.29*r))
    curve((right-.61*r,top+.03*r),(cx+.17*rx,top-2),(cx+.04*rx,top-min(4,r*.12)))
    path.setLineJoinStyle_(A.NSRoundLineJoinStyle)
    path.setLineCapStyle_(A.NSRoundLineCapStyle)
    return path


class GPGuidePanel(A.NSPanel):
    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


class GPGuideView(A.NSView):
    def drawRect_(self, dirty):
        x, y = self.target
        w, h = self.bounds().size
        dx, dy = (1 if x < w/2 else -1), (1 if y < h/2 else -1)
        mint = A.NSColor.colorWithSRGBRed_green_blue_alpha_(.4, .98, .81, 1)
        ink = A.NSColor.colorWithSRGBRed_green_blue_alpha_(.035, .07, .13, .96)
        if self.kind == 'show_drawing':
            path = A.NSBezierPath.bezierPath()
            side = min(w,h)-16
            def point(u,v):
                return w/2+(u-500)*side/1000, h/2-(v-500)*side/1000
            for op,values in self.commands:
                if op == 'M':
                    path.moveToPoint_(point(*values))
                elif op == 'L':
                    path.lineToPoint_(point(*values))
                else:
                    path.curveToPoint_controlPoint1_controlPoint2_(
                        point(*values[4:]), point(*values[:2]), point(*values[2:4]))
            path.setLineJoinStyle_(A.NSRoundLineJoinStyle)
            path.setLineCapStyle_(A.NSRoundLineCapStyle)
            for color, width in ((ink, 5), (mint, 2.5)):
                color.setStroke()
                path.setLineWidth_(width)
                path.stroke()
            return
        if self.kind == 'show_arrow':
            path = A.NSBezierPath.bezierPath()
            path.moveToPoint_((x + dx*48, y + dy*48))
            path.lineToPoint_((x, y))
            path.lineToPoint_((x + dx*17, y + dy*3))
            path.moveToPoint_((x, y))
            path.lineToPoint_((x + dx*3, y + dy*17))
            path.setLineJoinStyle_(A.NSRoundLineJoinStyle)
            path.setLineCapStyle_(A.NSRoundLineCapStyle)
            distance = 70
        elif self.kind == 'show_circle':
            path = loop(self.target, self.extent, (w,h))
            distance = (self.extent or (32,32))[1]/2 + 36
        else:
            r = 5
            path = A.NSBezierPath.bezierPathWithOvalInRect_(((x-r, y-r), (2*r, 2*r)))
            distance = r + 26
        widths = ((ink, 5), (mint, 2.7)) if self.kind == 'show_circle' else ((ink, 7), (mint, 3.5))
        for color, width in widths:
            color.setStroke()
            path.setLineWidth_(width)
            path.stroke()
        if self.label:
            style = A.NSMutableParagraphStyle.alloc().init()
            style.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
            attrs = {A.NSFontAttributeName: A.NSFont.boldSystemFontOfSize_(14),
                     A.NSForegroundColorAttributeName: A.NSColor.whiteColor(),
                     A.NSParagraphStyleAttributeName: style}
            text = A.NSString.stringWithString_(self.label)
            tw, th = text.sizeWithAttributes_(attrs)
            width = min(w-12, round(tw)+24)
            left = max(6, min(x + (48*dx if self.kind == 'show_arrow' else 0) - width/2, w-width-6))
            mid = max(18,min(h-18,y + dy*distance))
            badge = A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                ((left, mid-15), (width, 30)), 9, 9)
            ink.setFill()
            badge.fill()
            mint.setStroke()
            badge.stroke()
            text.drawInRect_withAttributes_(((left+11, mid-th/2), (width-22, th+1)), attrs)


def make_panel(mark, *, replacing=None):
    screen = next(s for s in A.NSScreen.screens()
                  if int(s.deviceDescription()['NSScreenNumber']) == mark.display[0])
    size = (420,420) if mark.kind == 'show_drawing' else (360,240)
    if mark.kind == 'show_circle' and mark.size:
        size = max(360,mark.size[0]+40), max(240,mark.size[1]+120)
    frame, target = placement(mark.display, mark.pos, bounds(screen.frame()),size)
    if mark.card:
        from card_panel import make_card
        anchor = frame[0]+target[0], frame[1]+target[1]
        frame, view = make_card(mark, screen, anchor, replacing)
    else:
        view = GPGuideView.alloc().initWithFrame_(A.NSMakeRect(0, 0, *frame[2:]))
        view.extent = mark.size
        view.target, view.kind, view.label = target, mark.kind, mark.label
        if mark.kind == 'show_drawing':
            view.commands = strokes(mark.label)
            view.label = ''
    return panel_for_view(frame,view)


def panel_for_view(frame, view):
    mask = A.NSWindowStyleMaskBorderless | A.NSWindowStyleMaskNonactivatingPanel
    panel = GPGuidePanel.alloc().initWithContentRect_styleMask_backing_defer_(
        A.NSMakeRect(*frame), mask, A.NSBackingStoreBuffered, False)
    panel.setReleasedWhenClosed_(False)
    panel.setOpaque_(False)
    panel.setBackgroundColor_(A.NSColor.clearColor())
    panel.setHasShadow_(False)
    panel.setIgnoresMouseEvents_(True)
    panel.setFloatingPanel_(True)
    panel.setHidesOnDeactivate_(False)
    panel.setCanHide_(False)
    panel.setMovable_(False)
    panel.setExcludedFromWindowsMenu_(True)
    panel.setAnimationBehavior_(A.NSWindowAnimationBehaviorNone)
    # Stay above floating palettes, the menu bar and open pop-up menus.
    panel.setLevel_(A.NSPopUpMenuWindowLevel + 1)
    panel.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 A.NSWindowCollectionBehaviorFullScreenAuxiliary |
                                 A.NSWindowCollectionBehaviorCanJoinAllApplications |
                                 A.NSWindowCollectionBehaviorIgnoresCycle)
    panel.setContentView_(view)
    return panel
