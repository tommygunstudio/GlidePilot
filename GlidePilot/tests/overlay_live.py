"""Opt-in Mac display test. No network, microphone, activation or posted events.
PYTHONPATH=. python tests/overlay_live.py <fresh directory>
"""
import asyncio
from collections import Counter
from io import BytesIO
import base64
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import AppKit as A
import Quartz as Q
import ScreenCaptureKit as SC
import numpy as np
from PIL import Image

from annotation_panel import GPGuidePanel
from annotations import Overlay, run as annotate
from mac_actions import same_patch
import view_guidance
from core import Action, action_position
from desktop import MacDesktop
from display_capture import DesktopCapture, region
from display_map import DesktopMap
from live_api import Track
from live_desktop import DesktopSource
import visual_loop as visual


def pump():
    A.NSRunLoop.currentRunLoop().runUntilDate_(A.NSDate.dateWithTimeIntervalSinceNow_(.12))


def canvas(scope):
    # A separate, non-activating process supplies real app windows. Only these
    # opaque backdrops and guide panels are allowed in evidence captures.
    panels = []
    for index, (_, _, (x,y,w,h)) in enumerate(scope.layout):
        height = Q.CGDisplayBounds(Q.CGMainDisplayID()).size.height
        mask = A.NSWindowStyleMaskBorderless | A.NSWindowStyleMaskNonactivatingPanel
        panel = GPGuidePanel.alloc().initWithContentRect_styleMask_backing_defer_(
            ((round(x+w/2)-320,round(height-y-h/2)-320),(640,640)),mask,A.NSBackingStoreBuffered,False)
        panel.setReleasedWhenClosed_(False)
        panel.setHidesOnDeactivate_(False)
        panel.setIgnoresMouseEvents_(True)
        panel.setHasShadow_(False)
        panel.setLevel_(A.NSPopUpMenuWindowLevel if index else A.NSFloatingWindowLevel)
        panel.setBackgroundColor_(A.NSColor.colorWithSRGBRed_green_blue_alpha_(.046,.093,.15,1))
        panel.orderFrontRegardless()
        panels.append(panel)
    pump()
    print(json.dumps([p.windowNumber() for p in panels]),flush=True)
    import select
    while not select.select([sys.stdin],[],[],0)[0]:
        pump()
    for panel in panels:
        panel.close()


def windows_for(ids):
    # Same capture pipeline with a strict allowlist, never save unrelated pixels.
    q = queue.Queue()
    SC.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_(
        False,True,lambda content,err:q.put(content))
    content = q.get(timeout=5)
    windows = [w for w in content.windows() if w.windowID() in ids]
    assert len(windows)==len(ids)
    return content,windows


def physical_panel(panel,pos,size):
    # Capture the window server's composited panel by ID independently of
    # GlidePilot's AppKit rasterizer and screen-to-Detail math.
    _,(window,) = windows_for({panel.windowNumber()})
    left,top = window.frame().origin
    w,h = map(int,window.frame().size)
    cfg = SC.SCStreamConfiguration.alloc().init()
    cfg.setShowsCursor_(False)
    cfg.setPixelFormat_(0x42475241)
    cfg.setWidth_(w)
    cfg.setHeight_(h)
    view = SC.SCContentFilter.alloc().initWithDesktopIndependentWindow_(window)
    q = queue.Queue()
    SC.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(
        view,cfg,lambda pic,err:q.put(pic))
    pic=q.get(timeout=4)
    data=Q.CGDataProviderCopyData(Q.CGImageGetDataProvider(pic))
    image=Image.frombytes('RGB',(w,h),bytes(data),'raw','BGRX',Q.CGImageGetBytesPerRow(pic),1)
    x,y=round(pos[0]-left)-size//2,round(pos[1]-top)-size//2
    return image.crop((x,y,x+size,y+size))


def isolated(driver,scope,ids):
    content,windows=windows_for(ids)
    cap = DesktopCapture(driver,scope)
    for d in content.displays():
        did = d.displayID()
        if did in cap.streams:
            cfg = cap.streams[did][1]
            cfg.setShowsCursor_(False)
            cap.streams[did] = SC.SCContentFilter.alloc().initWithDisplay_includingWindows_(d,windows),cfg
    return cap


def tile(image,scope,pos,crop=None,size=150):
    if crop:
        x,y,_,_ = region(scope,crop)
        u,v = pos[0]-x,pos[1]-y
    else:
        x,y,w,h = scope.bounds
        u,v = (pos[0]-x)*image.width/w,(pos[1]-y)*image.height/h
    l,t = round(u)-size//2,round(v)-size//2
    return image.crop((l,t,l+size,t+size))


def mint(image):
    r,g,b = np.asarray(image.convert('RGB'),dtype=float).transpose(2,0,1)
    return (g>135) & (g-r>45) & (b-r>20)


def tip(image):
    y,x = np.where(mint(image))
    assert len(x)>25
    mid = image.width/2
    # The ink has a rounded end. Locate its nearest pixel to the requested point.
    return float(np.min(np.hypot(x+.5-mid,y+.5-mid)))


def run(folder,driver,scope,ids,overlay):
    def report(key,value):
        if key=='annotation':overlay.apply(value)
    s = DesktopSource(driver,scope,None,False,report,threading.Event())
    s.prepare_desktop()
    assert s.guidance and s.visual and not s.actions
    call = SimpleNamespace(source=s,stop=s.stop,count=Counter(),log=print,fail=print)
    def video():
        return asyncio.run(Track(call,'video').recv()).to_image()
    points = []
    def mark(kind,display,text=''):
        x,y,w,h = display[2]
        u,v = scope.normalized((x+w/2,y+h/2,0,0))[:2]
        pos = action_position(Action('point','','',x=u,y=v),scope.bounds)
        step = view_guidance.parse(dict(kind=kind,text=text,x=u,y=v))
        s.view = visual.snapshot(s,dict(kind='observe'),s.generation,passive=True)
        from desktop import contains
        assert any(row[1] in ids and contains(row[3],pos) for row in s.view.rows)
        # Run the actual view-only window, pixel and display checks without AX.
        receipt = annotate(s,step,lambda:True,same_patch)
        assert receipt.startswith('Verified'),receipt
        pump()
        p = list(overlay.panels.values())[-1]
        assert p.ignoresMouseEvents() and not p.isKeyWindow() and not p.isMainWindow()
        target = visual.hit(s.view.rows,pos,display,driver,passive=True)
        assert target and target[1] in ids and p.level() > target[2] > 0
        print('Display',display[0],'fixture level',target[2],'arrow panel level',p.level())
        return pos,u,v

    for display in scope.layout:
        points.append(mark('show_arrow',display))
    actual = video()
    # Verify actual WindowServer stacking. An explicit include list can
    # reorder overlapping panels. Keep this unfiltered frame in memory only.
    physical = DesktopCapture(driver,scope)
    for d in windows_for(ids)[0].displays():
        did = d.displayID()
        if did in physical.streams:
            view = SC.SCContentFilter.alloc().initWithDisplay_excludingWindows_(d,[])
            physical.streams[did] = view, physical.streams[did][1]
    on_screen = physical.get(show_cursor=False)
    clean = isolated(driver,scope,ids)
    s.screen = clean
    outbound = video()
    for display,(pos,u,v),panel in zip(scope.layout,points,overlay.panels.values()):
        did = display[0]
        detail = visual.snapshot(s,dict(kind='magnify',x=u,y=v),s.generation,passive=True)
        a = tile(detail.render(),scope,pos,detail.crop)
        b = physical_panel(panel,pos,150)
        assert not mint(tile(detail.detail,scope,pos,detail.crop)).any()
        a.save(folder/f'live-{did}.png')
        b.save(folder/f'panel-{did}.png')
        errors = [tip(tile(frame,scope,pos)) for frame in (actual,outbound,on_screen)]
        overlap = (mint(a)&mint(b)).sum()/(mint(a)|mint(b)).sum()
        print('Display',did,'target',pos,'overview pixel distances',errors,
              'Detail pixel distances',tip(a),tip(b),'mask overlap',round(overlap,3))
        assert max(*errors,tip(a),tip(b))<=2 and overlap>.8
    overlay.clear()  # Explicit test-only teardown. No production panel is touched.
    pump()  # Let WindowServer retire the old panel IDs before the next fixture.
    text = ' '.join(Path(__file__).with_name('portrait.path').read_text().split())
    pos,u,v = mark('show_drawing',scope.layout[0],text)
    assert mint(tile(video(),scope,pos,size=220)).sum()>400
    view = visual.snapshot(s,dict(kind='magnify',x=u,y=v),s.generation,passive=True)
    event = visual.image_event('check','Drawing',view.render())
    encoded = event['item']['output'][1]['image_url'].split(',')[1]
    with Image.open(BytesIO(base64.b64decode(encoded))) as jpeg:
        assert mint(jpeg).sum()>500
        jpeg.save(folder/'assistant-view.png')
    image = tile(view.render(),scope,pos,view.crop,420)
    sample = physical_panel(next(iter(overlay.panels.values())),pos,420)
    overlap = (mint(image)&mint(sample)).sum()/(mint(image)|mint(sample)).sum()
    print('Portrait mask overlap',round(overlap,3))
    assert overlap>.85
    image.save(folder/'portrait.png')
    with Image.open(folder/'portrait.png') as reopened:
        assert image.tobytes()==reopened.convert('RGB').tobytes()
    assert len(overlay.panels)==1
    from stream_panel import StreamPanel
    ui=StreamPanel.__new__(StreamPanel)
    ui.live_overlay=overlay
    s.close()
    ui.clear_live_annotations()
    assert not overlay.panels and not visual.annotation_panels
    assert not __import__("annotation_image").layers


if __name__=='__main__':
    app=A.NSApplication.sharedApplication()
    def front():
        return A.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()
    before=front()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyAccessory)
    app.finishLaunching()
    driver=MacDesktop()
    scope=DesktopMap(driver.displays())
    if sys.argv[1]=='--canvas':
        canvas(scope)
    else:
        folder=Path(sys.argv[1])
        folder.mkdir()
        assert Q.CGPreflightScreenCaptureAccess() and len(scope.layout)>=2
        # ScreenCaptureKit needs a visible host window to exclude this process.
        host=GPGuidePanel.alloc().initWithContentRect_styleMask_backing_defer_(
            ((22,60),(120,26)),A.NSWindowStyleMaskNonactivatingPanel,A.NSBackingStoreBuffered,False)
        host.setIgnoresMouseEvents_(True)
        host.setHidesOnDeactivate_(False)
        host.setReleasedWhenClosed_(False)
        host.setContentView_(A.NSTextField.labelWithString_('Overlay check'))
        host.orderFrontRegardless()
        pump()
        overlay=Overlay()
        with subprocess.Popen([sys.executable,__file__,'--canvas'],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True) as child:
            try:
                ids=set(json.loads(child.stdout.readline()))
                assert front()==before
                run(folder,driver,scope,ids,overlay)
                assert front()==before and not app.isActive()
                print('Foreground unchanged. Saved and reopened portrait.')
            finally:
                overlay.clear()
                host.close()
                child.stdin.close()
