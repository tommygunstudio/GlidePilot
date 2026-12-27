"""Nonactivating AppKit reminder, separate from the Live controls."""
import Quartz  # Register Core Graphics types before setting layer colors.
import AppKit as A
import objc
from menu_bar import GPControlPanel, GPControlButton, color, symbol


class GPReminderTarget(A.NSObject):
    @objc.IBAction
    def choose_(self, sender):
        self.events.append((str(sender.identifier()), self.key, self.keys))


class Card:
    def __init__(self, events):
        self.target = GPReminderTarget.alloc().init()
        self.target.events = events
        mask = A.NSWindowStyleMaskBorderless | A.NSWindowStyleMaskNonactivatingPanel
        self.window = w = GPControlPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            A.NSMakeRect(0, 0, 398, 182), mask, A.NSBackingStoreBuffered, False)
        w.setReleasedWhenClosed_(False)
        w.setTitle_('GlidePilot reminder')
        w.setOpaque_(False)
        w.setBackgroundColor_(A.NSColor.clearColor())
        w.setHasShadow_(True)
        w.setFloatingPanel_(True)
        w.setHidesOnDeactivate_(False)
        w.setCanHide_(False)
        w.setExcludedFromWindowsMenu_(True)
        w.setAnimationBehavior_(A.NSWindowAnimationBehaviorNone)
        w.setLevel_(A.NSStatusWindowLevel)
        w.setCollectionBehavior_(A.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 A.NSWindowCollectionBehaviorFullScreenAuxiliary |
                                 A.NSWindowCollectionBehaviorCanJoinAllApplications |
                                 A.NSWindowCollectionBehaviorIgnoresCycle)
        body = w.contentView()
        body.setWantsLayer_(True)
        layer = body.layer()
        layer.setBackgroundColor_(color('101A28').CGColor())
        layer.setCornerRadius_(20)
        layer.setBorderWidth_(1.5)
        layer.setBorderColor_(color('68E5C6').CGColor())

        def label(x,y,width,height,size,ink):
            v = A.NSTextField.labelWithString_('')
            v.setFrame_(A.NSMakeRect(x,y,width,height))
            v.setFont_(A.NSFont.systemFontOfSize_weight_(size,A.NSFontWeightSemibold))
            v.setTextColor_(color(ink))
            v.setLineBreakMode_(A.NSLineBreakByTruncatingTail)
            body.addSubview_(v)
            return v

        def button(name,x,y,width,height,bg):
            b = GPControlButton.alloc().initWithFrame_(A.NSMakeRect(x,y,width,height))
            b.setIdentifier_(name)
            b.setButtonType_(A.NSButtonTypeMomentaryChange)
            b.setBordered_(False)
            b.setWantsLayer_(True)
            b.layer().setCornerRadius_(height/2)
            b.layer().setBackgroundColor_(color(bg).CGColor())
            b.setTarget_(self.target)
            b.setAction_('choose:')
            body.addSubview_(b)
            return b

        bell = A.NSImageView.alloc().initWithFrame_(A.NSMakeRect(20,140,19,22))
        bell.setImage_(symbol('bell.fill',16))
        bell.setContentTintColor_(color('68E5C6'))
        body.addSubview_(bell)
        self.header = label(47,139,211,22,14,'68E5C6')
        self.title = label(20,76,358,55,21,'F5F9FF')
        self.title.setUsesSingleLineMode_(False)
        self.title.setMaximumNumberOfLines_(2)
        self.title.cell().setWraps_(True)
        self.title.cell().setTruncatesLastVisibleLine_(True)
        self.note = label(20,59,358,17,12,'AEC1D5')
        self.more = button('next',259,137,119,28,'253448')
        self.snooze = button('snooze',20,15,176,36,'253448')
        self.dismiss = button('dismiss',204,15,174,36,'68E5C6')
        self.set_title(self.dismiss,'Dismiss','092A27')
        self.last = None

    @staticmethod
    def set_title(b,text,ink='F5F9FF'):
        attrs = {A.NSFontAttributeName:A.NSFont.boldSystemFontOfSize_(13),
                 A.NSForegroundColorAttributeName:color(ink)}
        b.setAttributedTitle_(A.NSAttributedString.alloc().initWithString_attributes_(text,attrs))
        b.setAccessibilityLabel_(text)

    def show(self,key,text,at,keys,options,ring):
        w = self.window
        screens = A.NSScreen.screens()
        if not screens:
            return
        if self.last is None or not any(A.NSIntersectsRect(w.frame(),s.visibleFrame()) for s in screens):
            mouse = A.NSEvent.mouseLocation()
            screen = next((s for s in screens if A.NSPointInRect(mouse,s.frame())),screens[0])
            f = screen.visibleFrame()
            w.setFrameTopLeftPoint_(A.NSMakePoint(A.NSMidX(f)-199,A.NSMaxY(f)-68))
        state = (key,text,tuple(keys),options)
        if self.last != state:
            self.last = state
            self.target.key, self.target.keys = key, tuple(keys)
            self.header.setStringValue_('GlidePilot  ·  '+at)
            self.title.setStringValue_(' '.join(text.split()))
            self.title.setAccessibilityLabel_(text)
            self.note.setStringValue_(f'Repeats every {options.repeat} min until dismissed'
                                      if options.repeat else 'One alert · stays until dismissed')
            self.more.setHidden_(len(keys)<2)
            self.set_title(self.more,f'Next  ·  {keys.index(key)+1} of {len(keys)}')
            self.set_title(self.snooze,f'Snooze {options.snooze} min')
        if ring or not w.isVisible():
            w.orderFrontRegardless()

    def hide(self):
        if self.last is not None:
            self.window.orderOut_(None)
            self.last = None

    def close(self):
        self.window.close()
