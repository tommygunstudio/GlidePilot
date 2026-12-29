"""Read-only target lookup for a single, delegated view-only Quick Command.

No input APIs. Preparations cannot draw. The caller owns cancellation, freshness
and the normal annotation receipt. Nothing recognized here goes into history.
"""
import hashlib
import io
import re
from dataclasses import dataclass
from functools import lru_cache

import annotations
import guide_bounds
import visual_loop as visual

COMMAND = re.compile(
    r'(?:(?:can|could|would) you )?(?:please )?'
    r'(circle|(?:put|draw|show) (?:a )?circle around|point (?:at|to)|'
    r'(?:(?:draw|put|show) )?(?:an )?arrow (?:at|to)) (.+?)(?:,? please)?')
POINTER_VERB = re.compile(
    r'\b(point|(?:(?:draw|put|show) )?(?:an )?arrow)(?: pointing)? (here|where .+?)(,? please)?$')
HERE = {'this','here','this one','this button','this field','the button here','the pointer','the cursor',
        'where i am pointing',"where i'm pointing",'what i am pointing at'}
BACK = {'it','that','that one','the same one','the one we just discussed'}
FACE = re.compile(r"(?:(the|his|her|their|[a-z]{2,24}'s) )?(head|face)")
UNSAFE = re.compile(r"\b(not|no|never|don't|instead|actually|also|then|and|or|but|except|"
                    r"wait|stop|cancel|click|type|open|send|delete|clear|undo|without|if|unless|"
                    r"my|your|all|both|these|those|his|her|their|him|them|me|it|that|this)\b")


@dataclass(frozen=True)
class Request:
    kind: str
    mode: str
    target: str
    xy: tuple | None = None


def words(text):
    return ' '.join(text.casefold().replace('’', "'").split())


def guide_prefix(text):
    return re.match(r'(?:(?:can|could|would) you )?(?:please )?'
                    r'(?:circle|draw|point|arrow)\b', words(text))


def parse(text, point, previous):
    if not text or len(text)>110:
        return
    phrase = words(text).rstrip(' .!?')
    phrase = POINTER_VERB.sub(r'\1 to \2\3', phrase)
    match = COMMAND.fullmatch(phrase)
    if not match:
        return
    verb, target = match.groups()
    kind = 'show_arrow' if 'circle' not in verb else 'show_circle'
    prior = previous[-1] if previous else {}
    ref = prior.get('reference')
    if target in HERE:
        return Request(kind,'pointer',target,tuple(point['xy'])) if point else None
    if target in BACK:
        return Request(kind,'prior',target,tuple(ref['xy'])) if ref and prior.get('_patch') else None
    face = FACE.fullmatch(target)
    if face:
        who = face[1]
        if who and who != 'the':
            if not ref or not prior.get('_patch'):
                return
            if who.endswith("'s") and not re.search(r'\b'+re.escape(who[:-2])+r'\b', words(prior['reply'])):
                return
            return Request(kind,'face',face[2],tuple(ref['xy']))
        return Request(kind,'face',face[2])
    # One exact visible label. No substring, fuzzy or semantic matches.
    if UNSAFE.search(target):
        return
    label = target.removeprefix('the ').removesuffix(' button').removesuffix(' field')
    if label in ('search box','search bar'):
        label = 'search'
    if re.fullmatch(r'[a-z][a-z0-9-]{1,23}(?: [a-z0-9-]{1,18}){0,2}',label):
        return Request(kind,'label',label)


def fingerprint(image, xy):
    """Compare a small ring around a previous pointer, excluding the cursor."""
    x,y = (round(v*n/1000) for v,n in zip(xy,image.size))
    patch = image.crop((x-54,y-46,x+54,y+46)).convert('L')
    patch.paste(0,(32,24,82,76))
    return hashlib.blake2s(patch.tobytes(),digest_size=16).digest()


@lru_cache(maxsize=1)
def framework():
    import objc
    import Foundation
    import Quartz
    objc.loadBundle('Vision',{},bundle_path='/System/Library/Frameworks/Vision.framework',
                    scan_classes=False)
    objc.registerMetaDataForSelector(b'VNImageRequestHandler',b'performRequests:error:',
                                     {'arguments':{3:{'type_modifier':b'o'}}})
    return objc.lookUpClass('VNImageRequestHandler')


def boxes(image, faces):
    """Local Vision rectangles only. No identity matching or speech recognition."""
    import Foundation
    import objc
    with objc.autorelease_pool():
        handler = framework()
        name = 'VNDetectFaceRectanglesRequest' if faces else 'VNRecognizeTextRequest'
        request = objc.lookUpClass(name).alloc().init()
        if not faces:
            request.setRecognitionLevel_(1)  # fast
            request.setUsesLanguageCorrection_(False)
        buf = io.BytesIO()
        image.convert('RGB').save(buf,format='JPEG',quality=90)
        data = Foundation.NSData.dataWithBytes_length_(buf.getvalue(),buf.tell())
        job = handler.alloc().initWithData_options_(data,Foundation.NSDictionary.dictionary())
        ok,_ = job.performRequests_error_([request],None)
        if not ok:
            return []
        result = []
        for obs in request.results():
            label = ''
            if not faces:
                candidates = obs.topCandidates_(1)
                if not candidates or candidates[0].confidence()<.5:
                    continue
                label = words(str(candidates[0].string()))
            (l,b),(w,h) = obs.boundingBox()
            result.append((label,round(1000*(l+w/2)),round(1000*(1-b-h/2)),
                           round(1000*w),round(1000*h)))
        return result


def resolve(request, image, prior):
    """Return a passive guidance argument in whole-desktop coordinates or abstain."""
    x,y = request.xy or (None,None)
    if request.mode in ('prior','face') and request.xy:
        if fingerprint(image, request.xy) != prior.get('_patch'):
            return
    text = ''
    if request.mode in ('label','face'):
        faces = request.mode=='face'
        matches = [(cx,cy,w,h) for label,cx,cy,w,h in boxes(image,faces)
                   if faces or label==request.target]
        if len(matches)!=1:
            return
        cx,cy,w,h = matches[0]
        if min(w,h)<1 or max(w,h)>750:
            return
        if faces:
            if request.xy and (abs(x-cx)>w*.65 or abs(y-cy)>h*.8):
                return
            if request.target=='head':
                cy -= round(h*.13)
                w,h = round(w*1.24),round(h*1.42)
        if not (w/2 <= cx <= 1000-w/2 and h/2 <= cy <= 1000-h/2):
            return
        x,y = cx,cy
        if request.kind=='show_circle':
            text = f'box {w} {h}'
    return dict(kind=request.kind,x=x,y=y,text=text)


def pointed_window(source):
    """Bind a shortcut to an actual visible window if the active app has none."""
    if not source.point:
        return
    try:
        x,y = source.point['xy']
        located = annotations.location(source.did,source.driver.displays(),None,
                                       dict(app='Screen',x=x,y=y))
        if located:
            display,pos,_ = located
            driver = source.driver
            target = visual.hit(visual.stack(driver),pos,display,driver,passive=True)
            if target and target[0]!=driver.own_pid:
                return visual.focus(driver,passive=True),target
    except Exception:
        return


def prepare(source, request, prior):
    view = visual.snapshot(source,dict(kind='observe'),source.generation,passive=True)
    if view.layers or view.crop:
        return
    args = resolve(request,view.pixels,prior)
    if not args:
        return
    if request.kind=='show_circle' and (request.mode in ('pointer','prior')
                                        or request.target=='search'):
        # “This” means the control under the pointer. A point alone is
        # insufficient evidence for its size. Let the worker inspect uncertain cases.
        located = annotations.location(source.did,source.did.layout,view,dict(args,app='Screen'))
        if not located:
            return
        display,pos,_ = located
        field = guide_bounds.field_edges(view.pixels,display[2],source.did.tile(display),pos)
        if not field:
            return
        center,_ = field
        target = annotations.surface(view.rows,pos,display,source.driver)
        if target is None or target != annotations.surface(view.rows,center,display,source.driver):
            return
        # Keep the original point for the fresh pixel check. fit() uses the
        # same immutable pixels to recenter and size the rendered outline.
        args['text'] = ''
    return view,args
