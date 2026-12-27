"""Synthetic AppKit checks on the connected displays. Never capture the desktop or send input."""
from collections import deque
import time
from unittest.mock import patch

import AppKit as A
import Quartz as Q

import annotation_image
from annotations import Mark, Overlay, Request
from panel_recovery import bounds


def main():
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyProhibited)
    front = A.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()
    screens = A.NSScreen.screens()
    queue = deque()
    overlay = Overlay(lambda delay,fn:queue.append((delay,fn)))
    owner = object()
    marks = []
    for i,screen in enumerate(screens):
        did = int(screen.deviceDescription()['NSScreenNumber'])
        box = bounds(Q.CGDisplayBounds(did))
        x,y,w,h = box
        for u,v,label in ((.06,.15,'Choose a project'),(.85,.85,'Write a message')):
            marks.append(Mark((did,False,box),(round(x+w*u),round(y+h*v)),'show_walkthrough',label))
    marks = marks[:6]
    try:
        with patch('walkthrough_panel.reduce_motion',return_value=False):
            req = Request(marks[0],lambda:True,time.monotonic(),owner=owner,more=tuple(marks[1:]))
            overlay.apply(req)
            shown = []
            while queue:
                delay, fn = queue.popleft()
                shown.append(overlay.progress)
                assert annotation_image.layers
                A.NSRunLoop.currentRunLoop().runUntilDate_(A.NSDate.dateWithTimeIntervalSinceNow_(delay/1000))
                fn()
            print(req.receipt.result(),round(time.monotonic()-req.started,3))
            assert req.receipt.result().startswith('Verified')
            assert set(shown)=={f'Step {i+1} of {len(marks)}' for i in range(len(marks))}
            assert not overlay.progress
            assert len(overlay.panels)==len(annotation_image.layers)==len(marks)
            for panel,layer,mark in zip(overlay.panels.values(),annotation_image.layers,marks):
                assert panel.isVisible() and panel.ignoresMouseEvents() and not panel.isKeyWindow()
                assert not panel.canBecomeMainWindow() and not panel.canBecomeKeyWindow()
                assert panel.styleMask() & A.NSWindowStyleMaskNonactivatingPanel
                assert panel.backgroundColor().alphaComponent()==0
                assert layer.display_id==mark.display[0]
                assert layer.rgba.getchannel('A').getextrema()==(0,255)
                view = panel.contentView()
                tx,ty = view.target
                x,y,w,h = layer.box
                assert (x+tx,y+h-ty)==mark.pos
                scale = layer.rgba.width/w
                assert layer.rgba.crop((int(tx*scale)-4,int((h-ty)*scale)-4,
                                        int(tx*scale)+4,int((h-ty)*scale)+4)).getbbox()
                print(mark.display[0],scale,mark.pos,'OK')
            assert A.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()==front
            assert not app.isActive()
            pending = Request(marks[0],lambda:True,time.monotonic(),more=tuple(marks[1:]))
            overlay.apply(pending)
            assert queue
            overlay.clear()
            queue.popleft()[1]()
            assert pending.receipt.result()=='Cancelled.'
            assert not overlay.panels and not annotation_image.layers and not queue
    finally:
        overlay.clear()


if __name__=='__main__':
    main()
