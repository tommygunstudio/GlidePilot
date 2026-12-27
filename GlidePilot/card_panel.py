"""Native, passive card content. No web views, external assets or interactive controls."""
from io import BytesIO
from math import ceil
import AppKit as A

from guide_cards import position
from panel_recovery import bounds


def color(value):
    r, g, b = bytes.fromhex(value.lstrip('#'))
    return A.NSColor.colorWithSRGBRed_green_blue_alpha_(r/255, g/255, b/255, 1)


def rounded(x, y, w, h, radius, fill):
    path = A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(((x,y),(w,h)), radius, radius)
    color(fill).setFill()
    path.fill()
    return path


def text(value, size, tint, bold=False, align=A.NSTextAlignmentLeft, *, single=False):
    style = A.NSMutableParagraphStyle.alloc().init()
    style.setLineSpacing_(2)
    style.setAlignment_(align)
    if single:
        style.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
    font = A.NSFont.boldSystemFontOfSize_ if bold else A.NSFont.systemFontOfSize_
    attrs = {A.NSFontAttributeName: font(size), A.NSForegroundColorAttributeName: color(tint),
             A.NSParagraphStyleAttributeName: style}
    return A.NSAttributedString.alloc().initWithString_attributes_(value, attrs)


def height(line, width):
    rect = line.boundingRectWithSize_options_((width, 2000), A.NSStringDrawingUsesLineFragmentOrigin)
    return ceil(rect.size.height)+2


def layout(card, width):
    inner = width-40
    heading = text(card.title, 19, '112335', True)
    content_y = 40 + height(heading, inner) + 7
    if card.style == 'note':
        content = text(card.data[0], 16, '304459')
        body_h = height(content, inner)
    elif card.style == 'bars':
        content = card.data
        body_h = len(content)*32
    elif card.style == 'palette':
        content = card.data
        body_h = 82 if len(content) <= 3 else 164
    else:
        tile, = card.data
        stream = BytesIO()
        tile.save(stream, format='PNG')
        data = A.NSData.dataWithBytes_length_(stream.getvalue(), stream.tell())
        content = A.NSImage.alloc().initWithData_(data)
        if not content:
            raise ValueError('Preview unavailable')
        body_h = min(258, ceil(inner*tile.height/tile.width))
    return (width, content_y+body_h+18), (card.style, heading, content, content_y)


class GPCardView(A.NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, dirty):
        style, heading, content, y = self.elements
        width, h = self.bounds().size
        w = width-40
        rounded(0, 0, width, h, 18, 'ADBFC4')
        rounded(1, 1, width-2, h-2, 17, 'F8FCFC')
        # Keep GlidePilot's identity visible when a card overlaps an app.
        rounded(20, 16, 15, 15, 5, '126D6A')
        plane = A.NSBezierPath.bezierPath()
        plane.moveToPoint_((23,23))
        for point in ((32,19),(28,28),(27,24)):
            plane.lineToPoint_(point)
        plane.closePath()
        color('8AF4D7').setFill()
        plane.fill()
        tag = dict(note='NOTE', bars='COMPARISON', palette='PALETTE', crop='SNAPSHOT')[style]
        text('GLIDEPILOT   /   '+tag, 11, '136962', True).drawAtPoint_((42,16))
        heading.drawInRect_(((20,40),(w,y-47)))
        if style == 'note':
            content.drawInRect_(((20,y),(w,h-y-16)))
        elif style == 'bars':
            maximum = max(float(v) for _, v in content) or 1
            labels = [(text(key,13,'304459',single=True), text(v,13,'112335',True)) for key,v in content]
            label_w = min(w*.39, max(ceil(a.size().width) for a,b in labels)+4)
            value_w = max(ceil(b.size().width) for a,b in labels)
            track = w-label_w-value_w-24
            if track < 24:
                raise ValueError('Preview requires a wider display')
            for (_, value), (name, number) in zip(content, labels):
                name.drawInRect_(((20,y+7),(label_w,22)))
                x = 32+label_w
                rounded(x,y+11,track,10,5,'DEEBED')
                length = float(value)/maximum*track
                if length:
                    rounded(x,y+11,length,10,min(5,length/2),'128678')
                number.drawAtPoint_((20+w-number.size().width,y+7))
                y += 32
        elif style == 'palette':
            columns = len(content) if len(content)<=3 else (len(content)+1)//2
            cell = (w+8)/columns-8
            for i, code in enumerate(content):
                x = 20+(i%columns)*(cell+8)
                top = y+(i//columns)*82
                rounded(x,top,cell,52,9,'D1DFE2')
                rounded(x+1,top+1,cell-2,50,8,code)
                text(code.upper(),12,'304459',True,A.NSTextAlignmentCenter).drawInRect_(((x,top+56),(cell,22)))
        else:
            iw, ih = content.size()
            scale = min(w/iw, (h-y-18)/ih)
            dw, dh = iw*scale, ih*scale
            A.NSGraphicsContext.saveGraphicsState()
            try:
                rounded(20,y,w,h-y-18,10,'E4EDEE').addClip()
                content.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
                    ((20+(w-dw)/2,y),(dw,dh)), A.NSZeroRect, A.NSCompositingOperationSourceOver, 1, True, None)
            finally:
                A.NSGraphicsContext.restoreGraphicsState()


def make_card(mark, screen, anchor, replacing):
    visible = bounds(screen.visibleFrame())
    width = min(visible[2]-16, dict(note=352, palette=364, bars=410, crop=444)[mark.card.style])
    if width < 300:
        raise ValueError('Display too narrow for a card')
    size, elements = layout(mark.card, width)
    occupied = [bounds(win.frame()) for win in A.NSApplication.sharedApplication().windows()
                if win.isVisible() and win.windowNumber() != replacing and win.screen() == screen]
    frame = position(anchor, mark.size, visible, size, occupied)
    view = GPCardView.alloc().initWithFrame_(A.NSMakeRect(0, 0, *size))
    view.elements = elements
    return frame, view
