"""AppKit rendering for a persistent, noninteractive guide."""
import AppKit as A

from annotations import placement
from panel_recovery import bounds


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
        else:
            r = 19 if self.kind == 'show_circle' else 5
            path = A.NSBezierPath.bezierPathWithOvalInRect_(((x-r, y-r), (2*r, 2*r)))
            distance = r + 26
        for color, width in ((ink, 7), (mint, 3.5)):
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
            mid = y + dy*distance
            badge = A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                ((left, mid-15), (width, 30)), 9, 9)
            ink.setFill()
            badge.fill()
            mint.setStroke()
            badge.stroke()
            text.drawInRect_withAttributes_(((left+11, mid-th/2), (width-22, th+1)), attrs)


def make_panel(mark):
    screen = next(s for s in A.NSScreen.screens()
                  if int(s.deviceDescription()['NSScreenNumber']) == mark.display[0])
    frame, target = placement(mark.display, mark.pos, bounds(screen.frame()))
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
    panel.setLevel_(A.NSFloatingWindowLevel + 2)
    panel.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 A.NSWindowCollectionBehaviorFullScreenAuxiliary |
                                 A.NSWindowCollectionBehaviorCanJoinAllApplications |
                                 A.NSWindowCollectionBehaviorIgnoresCycle)
    view = GPGuideView.alloc().initWithFrame_(A.NSMakeRect(0, 0, *frame[2:]))
    view.target, view.kind, view.label = target, mark.kind, mark.label
    panel.setContentView_(view)
    return panel
