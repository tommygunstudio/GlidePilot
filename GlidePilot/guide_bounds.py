"""Fit passive ink in Mac points from the clean shared image. No AX or input."""
from PIL import Image


def field_edges(image, display, tile, pos):
    """Recognize a field/button by paired horizontal edges and two end caps.

    Search only around the requested point, within its display. Working at
    most at 1 pixel per point keeps the thresholds independent of Retina.
    """
    x, y, w, h = display
    l, t, r, b = tile
    sx, sy = (r-l)/w, (b-t)/h
    px, py = pos
    a, c = max(x, px-380), max(y, py-60)
    end, bottom = min(x+w, px+380), min(y+h, py+60)
    box = (round(l+(a-x)*sx), round(t+(c-y)*sy),
           round(l+(end-x)*sx), round(t+(bottom-y)*sy))
    width = min(box[2]-box[0], round(end-a))
    height = min(box[3]-box[1], round(bottom-c))
    if width < 24 or height < 10:
        return
    small = image.crop(box).convert('L').resize((width,height), Image.Resampling.BILINEAR)
    data = small.load()
    dx, dy = (end-a)/width, (bottom-c)/height
    u, v = round((px-a)/dx), round((py-c)/dy)
    # Require a continuous contrast step through the middle of each edge.
    # Skip letters, thin separators and unrelated rows spanning the window.
    def edge(direction):
        for j in range(v+direction*max(3,round(6/dy)), height-1 if direction>0 else 0, direction):
            def contrast(i):
                return (data[i,j-direction]-data[i,j+direction])
            span = max(5,round(14/dx))
            seed = [contrast(i) for i in range(max(0,u-span), min(width,u+span+1))]
            if not seed:
                continue
            sign = 1 if sum(seed)>0 else -1
            if sum(n*sign>=10 for n in seed) < .78*len(seed):
                continue
            def limit(step):
                i = u
                while 0 <= i < width and contrast(i)*sign>=8:
                    i += step
                return i
            left, right = limit(-1), limit(1)
            if (right-left)*dx >= 32 and left>=0 and right<width:
                return left, right, j, sign
    top, base = edge(-1), edge(1)
    if not top or not base or top[3]!=base[3]:
        return
    if max(abs(top[i]-base[i])*dx for i in (0,1))>12:
        return
    mid = (top[2]+base[2])//2
    high = (base[2]-top[2])*dy
    if not 13 <= high <= 80 or abs(mid-v)*dy > .4*high:
        return
    # Rounded corners can shorten both horizontal edges by half a row.
    def cap(i, direction):
        radius = max(1,round(high*.12/dy))
        for d in range(-round(4/dx),round((high*.6+4)/dx)+1):
            k = i+direction*d
            if 1 <= k < width-1:
                samples = [top[3]*(data[k-direction,j]-data[k+direction,j])
                           for j in range(mid-radius,mid+radius+1)]
                if sum(n>=9 for n in samples) >= .6*len(samples):
                    return k
    left, right = cap(top[0],-1), cap(top[1],1)
    if left is None or right is None:
        return
    wide = (right-left)*dx
    if wide >= 1.5*high and abs((left+right)/2-u)*dx <= wide*.38:
        return (round(a+(left+right)*dx/2),round(c+mid*dy)), (round(wide),round(high))


def fit(scope, display, view, step, pos, size):
    """Normalized dimensions refer to the model's image, including close-ups."""
    _, _, w, h = scope.bounds
    if step['app']=='Detail':
        w, h = w*view.crop[2]/1000, h*view.crop[3]/1000
    estimate = (round(w*size[0]/1000), round(h*size[1]/1000)) if size else None
    # Ignore existing ink. It must never become the detected control.
    field = field_edges(view.pixels, display[2], scope.tile(display), pos)
    if field and (not estimate or all(.5*actual <= expected <= 1.8*actual
                                      for actual,expected in zip(field[1],estimate))):
        pos, estimate = field
    wide, high = estimate or (32,32)
    return pos, (min(display[2][2],max(18,wide)), min(display[2][3],max(16,high)))
