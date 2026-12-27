"""Show synthetic, nonactivating guidance on each Mac display, without Live or input."""
import time

import AppKit as A
import Quartz as Q
from PIL import Image

import annotation_image
from annotations import Mark, Overlay, Request
from guide_cards import parse, Card
from panel_recovery import bounds


def main():
    app = A.NSApplication.sharedApplication()
    app.setActivationPolicy_(A.NSApplicationActivationPolicyProhibited)
    assert app.activationPolicy() == A.NSApplicationActivationPolicyProhibited
    front = A.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()
    overlay = Overlay()
    owner = object()
    cards = [parse('show_card','Weekend on the coast | Walk the north trail on Saturday. Check the tide before you go.'),
             parse('show_preview','bars | Walking time in hours | Friday=2 | Saturday=4.5 | Sunday=3'),
             parse('show_preview','palette | Sea glass | #174B6A | #21887E | #72D4BB'),
             Card('crop','Route detail',(Image.new('RGB',(180,120),'#426ABC'),))]
    for screen in A.NSScreen.screens():
        did = int(screen.deviceDescription()['NSScreenNumber'])
        box = bounds(Q.CGDisplayBounds(did))
        x,y,w,h = box
        try:
            for i, card in enumerate(cards):
                mark = Mark((did,False,box),(x+w/2,y+h/2),'show_card' if i==0 else 'show_preview','',None,card)
                request = Request(mark,lambda:True,time.monotonic(),owner=owner,
                                  replace_view=annotation_image.layers if i==3 else None)
                overlay.apply(request)
                assert request.receipt.result().startswith('Verified')
                assert request.replaced == (i==3)
                assert len(overlay.panels) == len(annotation_image.layers) == min(i+1,3)
                panel = list(overlay.panels.values())[-1]
                assert panel.isVisible() and panel.ignoresMouseEvents() and not panel.isKeyWindow()
                assert not panel.canBecomeMainWindow() and not panel.canBecomeKeyWindow()
                assert panel.styleMask() & A.NSWindowStyleMaskNonactivatingPanel
                assert not panel.isOpaque() and panel.backgroundColor().alphaComponent()==0
                assert A.NSContainsRect(screen.visibleFrame(),panel.frame())
                for other in list(overlay.panels.values())[:-1]:
                    assert not A.NSIntersectsRect(panel.frame(),other.frame())
                layer = annotation_image.layers[-1]
                assert layer.display_id == did and layer.rgba.getchannel('A').getextrema()==(0,255)
                assert A.NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier() == front
                assert not app.isActive()
                print(did,screen.backingScaleFactor(),card.style,'OK')
        finally:
            overlay.clear()
            assert not annotation_image.layers and not overlay.panels


if __name__=='__main__':
    main()
