"""Fit passive ink in Mac points from the clean shared image. No AX or input."""
from PIL import Image


def rounded_field(small, u, v, dx, dy):
    """Pair long edges on either side of the pointer, then verify both caps.

    Use contrast over several pixels so a thin rim, I-beam or label can
    interrupt an edge without splitting the field. All limits are Mac points.
    """
    import numpy as np
    pixels = np.asarray(small, dtype=np.int16)
    height, width = pixels.shape
    depth = max(2, round(3/dy))
    if height < 2*depth+4 or width*dx < 60:
        return
    differences = pixels[2*depth:] - pixels[:-2*depth]
    gap = max(2, round(10/dx))
    edges = []
    for sign in (1, -1):
        mask = differences*sign >= 9
        for row in np.flatnonzero(mask.sum(axis=1)*dx >= 38):
            y = int(row)+depth
            if abs(y-v)*dy > 65:
                continue
            xs = np.flatnonzero(mask[row])
            for run in np.split(xs, np.flatnonzero(np.diff(xs)>gap)+1):
                left,right = int(run[0]),int(run[-1])
                if ((right-left)*dx >= 44 and left-2*gap <= u <= right+2*gap
                        and len(run) >= .74*(right-left)):
                    edges.append((y,sign,left,right))
    candidates = []
    for top,sign,l,r in edges:
        if top > v+1:
            continue
        for base,other,left,right in edges:
            h = (base-top)*dy
            if (base < v-1 or sign==other or not 14 <= h <= 68
                    or max(abs(l-left),abs(r-right))*dx > 15):
                continue
            mid = (top+base)//2
            radius = max(1,round(.13*h/dy))
            def cap(start,direction):
                d = max(2,round(3/dx))
                best = None
                # An icon or caret can have more contrast than the cap.
                # A real cap has the surrounding background immediately outside.
                outside = np.median(pixels[[top-depth,base+depth],max(l,left):min(r,right)])
                for offset in range(-round(5/dx),round((h*.65+5)/dx)+1):
                    k = start+direction*offset
                    if not d <= k < width-d:
                        continue
                    band = pixels[mid-radius:mid+radius+1]
                    exterior = band[:,k+direction*d]
                    if (np.abs(exterior-outside)<10).sum() < .6*len(exterior):
                        continue
                    score = sign*(band[:,k-direction*d]-exterior)
                    if (score>=8).sum() >= .65*len(score):
                        inner = sign*(band[:,k-direction]-band[:,k+direction])
                        strength = int((score+2*inner).sum())
                        if best is None or strength>best[0]:
                            best = strength,k
                return best and best[1]
            x1,x2 = cap(min(l,left),-1),cap(max(r,right),1)
            if x1 is None or x2 is None or not x1 <= u <= x2:
                continue
            w = (x2-x1)*dx
            if not 1.7*h <= w <= 24*h:
                continue
            # Prefer a consistent fill across the width and both rims.
            inside = pixels[top+depth:base-depth+1,x1+1:x2]
            if not inside.size:
                continue
            fill = np.median(inside)
            if (np.abs(inside-fill)<12).mean() < .56:
                continue
            outside = pixels[[top-depth,base+depth],max(l,left):min(r,right)]
            if ((fill-outside)*sign>=8).mean() < .78:
                continue
            # Localize the strongest step at each rim, avoiding a spurious
            # reversed pair just inside a contrasting border.
            span = slice(max(l,left),min(r,right))
            contrast = sign*(pixels[top+1,span]-pixels[top-1,span]
                             + pixels[base-1,span]-pixels[base+1,span])
            if np.median(contrast) < 10:
                continue
            rank = (abs((top+base)/2-v)*dy + max(abs(l-left),abs(r-right))*dx
                    - .35*np.median(contrast))
            candidates.append((rank,(x1+x2)/2,(top+base)/2,w,h))
    if candidates:
        _,cx,cy,w,h = min(candidates)
        return cx,cy,w,h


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
    rounded = rounded_field(small,u,v,dx,dy)
    if rounded:
        cx,cy,wide,high = rounded
        return (round(a+cx*dx),round(c+cy*dy)),(round(wide),round(high))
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
