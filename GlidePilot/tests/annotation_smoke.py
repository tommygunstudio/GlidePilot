"""Offscreen AppKit check. Run with PYTHONPATH=. in a separate Mac process."""
from io import BytesIO

import AppKit as A
import Quartz as Q
from PIL import Image

from annotation_panel import make_panel
from annotations import Mark, SHOW
from panel_recovery import bounds


def main():
    app = A.NSApplication.sharedApplication()
    if app.activationPolicy() != A.NSApplicationActivationPolicyProhibited:
        app.setActivationPolicy_(A.NSApplicationActivationPolicyProhibited)
    assert app.activationPolicy() == A.NSApplicationActivationPolicyProhibited
    screens = A.NSScreen.screens()
    assert screens
    for screen in screens:
        did = int(screen.deviceDescription()['NSScreenNumber'])
        sx, sy, sw, sh = bounds(screen.frame())
        box = bounds(Q.CGDisplayBounds(did))
        x, y, w, h = box
        for kind in (*SHOW, 'show_drawing'):
            mark = Mark((did, bool(Q.CGDisplayIsBuiltin(did)), box), (x+w/2, y+h/2), kind,
                        'M100,100 L900,900' if kind=='show_drawing' else ('' if kind=='show_circle' else 'Example'),
                        (212,28) if kind=='show_circle' else None)
            panel = make_panel(mark)
            try:
                assert panel.styleMask() & A.NSWindowStyleMaskNonactivatingPanel
                assert panel.ignoresMouseEvents() and not panel.canBecomeKeyWindow()
                assert not panel.canBecomeMainWindow() and not panel.hidesOnDeactivate()
                assert not panel.isOpaque() and panel.backgroundColor().alphaComponent() == 0
                view = panel.contentView()
                left, bottom, _, _ = bounds(panel.frame())
                assert (left+view.target[0], bottom+view.target[1]) == (sx+sw/2, sy+sh/2)
                bitmap = view.bitmapImageRepForCachingDisplayInRect_(view.bounds())
                view.cacheDisplayInRect_toBitmapImageRep_(view.bounds(), bitmap)
                data = bitmap.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {})
                with Image.open(BytesIO(bytes(data))) as image:
                    alpha = image.convert('RGBA').getchannel('A')
                    assert alpha.getextrema() == (0, 255)
                    assert alpha.getpixel((0, 0)) == 0
                    if kind=='show_circle':
                        scale = image.width/view.bounds().size.width
                        l,t,r,b = alpha.getbbox()
                        assert 232 <= (r-l)/scale <= 250 and 48 <= (b-t)/scale <= 60
                        cx, cy = image.width//2, image.height//2
                        assert not alpha.crop((cx-100*scale,cy-12*scale,cx+100*scale,cy+12*scale)).getbbox()
                    assert alpha.crop((0,0,image.width,image.height//2)).getbbox()
                    assert alpha.crop((0,image.height//2,image.width,image.height)).getbbox()
                assert not panel.isVisible()
                print(kind, screen.backingScaleFactor(), 'OK')
            finally:
                panel.close()


if __name__ == '__main__':
    main()
