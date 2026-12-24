"""Publish actual AppKit pixels to capture workers without exposing the control UI."""
from dataclasses import dataclass
from io import BytesIO

from PIL import Image

# A tuple replacement publishes the whole stack at once. Never mutate a published tile.
layers = ()


@dataclass(frozen=True, eq=False)
class Layer:
    display_id: int
    box: tuple  # Global Quartz points, top left.
    rgba: Image.Image


def raster(panel):
    """Main thread only. Use the ordered window's real frame and backing resolution."""
    import AppKit as A
    import Quartz as Q
    from panel_recovery import bounds
    screen = panel.screen()
    did = int(screen.deviceDescription()['NSScreenNumber'])
    sx, sy, _, sh = bounds(screen.frame())
    dx, dy, _, _ = bounds(Q.CGDisplayBounds(did))
    x, y, w, h = bounds(panel.frame())
    box = (dx+x-sx, dy+sy+sh-y-h, w, h)
    view = panel.contentView()
    view.displayIfNeeded()
    bitmap = view.bitmapImageRepForCachingDisplayInRect_(view.bounds())
    view.cacheDisplayInRect_toBitmapImageRep_(view.bounds(), bitmap)
    data = bitmap.representationUsingType_properties_(A.NSBitmapImageFileTypePNG, {})
    with Image.open(BytesIO(bytes(data))) as image:
        rgba = image.convert('RGBA')
    if not rgba.getbbox():
        raise ValueError('Empty annotation')
    return Layer(did, box, rgba)


def composite(image, scope, stack, crop=None):
    """Only the outbound image receives ink. Map each tile exactly as DesktopMap does."""
    if not stack or not hasattr(scope, 'layout'):
        return image
    if crop:
        from display_capture import region
        left, top, right, bottom = region(scope, crop)
    result = image
    for layer in stack:
        display = next((d for d in scope.layout if d[0] == layer.display_id), None)
        if not display:
            continue
        x, y, w, h = layer.box
        if crop:
            sx, sy = image.width/(right-left), image.height/(bottom-top)
            u, v = (x-left)*sx, (y-top)*sy
        else:
            a, b, r, t = scope.tile(display)
            l, top_y, dw, dh = display[2]
            sx, sy = (r-a)/dw, (t-b)/dh
            u, v = a+(x-l)*sx, b+(y-top_y)*sy
        x0, y0, x1, y1 = round(u), round(v), round(u+w*sx), round(v+h*sy)
        if x1 <= 0 or y1 <= 0 or x0 >= image.width or y0 >= image.height:
            continue
        if result is image:
            result = image.copy()
        tile = layer.rgba.resize((max(1,x1-x0),max(1,y1-y0)), Image.Resampling.LANCZOS)
        result.paste(tile, (x0,y0), tile)
    return result
