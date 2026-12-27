"""One model turn, one observed image and a bounded set of passive callouts."""
import re

KIND = 'show_walkthrough'
VOICE = (
    'For a tour, overview, numbered steps or a request to point out several visible things, '
    'delegate one numbered walkthrough immediately. Ask for all visible targets in one call. '
    'Once verified, explain the numbered steps briefly in order unless asked for visuals alone. '
    'When asked to wait between steps, show just one step instead. Never operate controls for a tour. '
)
GUIDE = (
    'For a tour or multiple visible targets use show_walkthrough ONCE, not separate arrows. '
    'Use x,y for the FIRST target. In text put its short label, then | X,Y Label for each further target. '
    'Example with first x=100 y=80: "New chat | 160,340 Pick a project | 640,910 Type here". '
    'Use 2-6 distinct visible targets in the same image, integers 0-1000 from top left. '
    'Labels up to 36 characters each. Numbers are automatic. Only include visible steps, never guess hidden ones. '
    'For a correction use replace_walkthrough. For wordless or single-step help use ordinary marks. '
    'Inspect the result and summarize the numbered labels in order for speech. '
)


def parse(step):
    parts = [p.strip() for p in step['text'].split('|')]
    if not 2 <= len(parts) <= 6:
        raise ValueError
    points = [(step['x'], step['y'], parts[0])]
    for part in parts[1:]:
        match = re.fullmatch(r'([0-9]{1,4}) *, *([0-9]{1,4}) +(.+)', part)
        if not match:
            raise ValueError
        points.append((int(match[1]), int(match[2]), match[3].strip()))
    if any(not 0 <= x <= 1000 or not 0 <= y <= 1000 or not 1 <= len(label) <= 36
           or not label.isprintable() for x,y,label in points):
        raise ValueError
    if len({(x,y) for x,y,_ in points}) != len(points):
        raise ValueError
    return points


def layout(point, width, screen, visible, obstacles):
    """AppKit points. Prefer open horizontal leaders, then vertical or diagonal ones."""
    x,y = point
    left,bottom,w,h = visible
    # Reject a narrow screen, never a short label such as "Save".
    if w-16 < 100 or 34+16 > h:
        raise ValueError('Screen too small for a walkthrough')
    width, height = min(width, w-16), 34
    candidates = []
    for distance in (64,110,162):
        for dx,dy in ((1,0),(-1,0),(0,-1),(0,1),(1,-1),(-1,-1),(1,1),(-1,1)):
            a = round(x + dx*(distance+width/2) - width/2)
            b = round(y + dy*(distance+height/2) - height/2)
            a = max(left+8,min(a,left+w-width-8))
            b = max(bottom+8,min(b,bottom+h-height-8))
            # Leader meets the nearest edge, inset from rounded corners.
            sx = max(a+14,min(x,a+width-14)) if y<b or y>b+height else (a if x<a else a+width)
            sy = max(b+8,min(y,b+height-8)) if x<a or x>a+width else (b if y<b else b+height)
            length = ((sx-x)**2+(sy-y)**2)**.5
            if length < 42 or a-12<=x<=a+width+12 and b-12<=y<=b+height+12:
                continue
            overlap = sum(max(0,min(a+width+5,l+u)-max(a-5,l)) *
                          max(0,min(b+height+5,t+v)-max(b-5,t)) for l,t,u,v in obstacles)
            score = (overlap, abs(length-64)+12*bool(dy))
            candidates.append((score,(a,b,width,height),(sx,sy)))
    if not candidates:
        raise ValueError('No space for a walkthrough')
    _, badge, tail = min(candidates, key=lambda item:item[0])
    a,b,_,_ = badge
    l,t,sw,sh = screen
    ox,oy = max(l,min(x,a)-12),max(t,min(y,b)-12)
    right,top = min(l+sw,max(x,a+width)+12),min(t+sh,max(y,b+height)+12)
    return (ox,oy,right-ox,top-oy), badge, tail
