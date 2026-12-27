"""Click-through numbered leaders, animated by the overlay's UI timer."""
import math
import AppKit as A

from card_panel import color, rounded, text
from panel_recovery import bounds
from walkthrough import layout


class GPWalkthroughView(A.NSView):
    def drawRect_(self, dirty):
        A.NSRectFillUsingOperation(self.bounds(), A.NSCompositingOperationClear)
        x,y = self.target
        a,b,w,h = self.badge
        sx,sy = self.tail
        dx,dy = x-sx,y-sy
        length = math.hypot(dx,dy)
        u,v = dx/length,dy/length
        t = self.fraction
        end = sx+dx*t,sy+dy*t
        path = A.NSBezierPath.bezierPath()
        path.moveToPoint_((sx,sy))
        path.lineToPoint_(end)
        for side in (-1,1):
            path.moveToPoint_(end)
            path.lineToPoint_((end[0]-11*u+side*6*v,end[1]-11*v-side*6*u))
        path.setLineCapStyle_(A.NSRoundLineCapStyle)
        for tint, thickness in (('101D2C',5),('74F1D4',2.6)):
            color(tint).setStroke()
            path.setLineWidth_(thickness)
            path.stroke()
        rounded(a,b,w,h,16,'101D2C')
        rounded(a+5,b+5,24,24,12,'74F1D4')
        self.digit.drawAtPoint_((a+17-self.digit.size().width/2,b+9))
        self.caption.drawInRect_(((a+36,b+5),(w-46,21)))


def prepare(marks, replacing):
    """Build separate small tiles, including for tours that span displays."""
    screens = {int(s.deviceDescription()['NSScreenNumber']):s for s in A.NSScreen.screens()}
    occupied = [bounds(win.frame()) for win in A.NSApplication.sharedApplication().windows()
                if win.isVisible() and win.windowNumber() not in replacing]
    anchors = []
    for mark in marks:
        screen = screens[mark.display[0]]
        l,b,w,h = bounds(screen.frame())
        x,y,dw,dh = mark.display[2]
        if (dw,dh)!=(w,h):
            raise ValueError('Display changed')
        point = (l+mark.pos[0]-x,b+h-(mark.pos[1]-y))
        anchors.append((screen,point))
        occupied.append((point[0]-20,point[1]-16,40,32))
    for number,(mark,(screen,point)) in enumerate(zip(marks,anchors),1):
        caption = text(mark.label,14,'F7FCFF',True,single=True)
        width = math.ceil(caption.size().width)+52
        frame,badge,tail = layout(point,width,bounds(screen.frame()),bounds(screen.visibleFrame()),occupied)
        occupied.append(badge)
        ox,oy,w,h = frame
        view = GPWalkthroughView.alloc().initWithFrame_(A.NSMakeRect(0,0,w,h))
        view.target = point[0]-ox,point[1]-oy
        view.tail = tail[0]-ox,tail[1]-oy
        view.badge = badge[0]-ox,badge[1]-oy,*badge[2:]
        view.caption = caption
        view.digit = text(str(number),14,'092A27',True)
        view.fraction = 1.0
        yield frame,view


def reduce_motion():
    return A.NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion()
