"""A disposable thread. No native input, clipboard, microphone or desktop capture."""
from unittest.mock import Mock
from PIL import Image, ImageDraw
from display_map import DesktopMap
import test_visual_loop


class Thread:
    def __init__(self, pages=33, fail_at=None):
        v = self.v = test_visual_loop.Visual()
        v.setUp()
        self.s, self.c, self.d = v.s,v.c,v.d
        self.s.did = DesktopMap(((3,True,(0,0,960,640)),))
        self.d.displays.return_value = self.s.did.layout
        v.sim.rows = {21:(0,0,960,640)}
        v.sim.apps = {21:100}
        v.sim.owner[100] = 'Test Thread'
        self.d.foreground.return_value = (100,'Test Thread')
        self.d.input_allowed.return_value = True
        self.pages = pages
        self.index = 0
        self.fail_at = fail_at
        self.failures = 0
        self.posts = []
        self.screen = self.page()
        self.s.screen.get.side_effect = self.capture
        q = self.d.q
        q.CGEventCreateScrollWheelEvent.side_effect = lambda _,unit,n,delta: ('wheel',delta)
        q.CGEventPost.side_effect = self.post
        self.d.ax.AXUIElementCopyElementAtPosition.side_effect = lambda *_:(0,'area')
        self.d.ax.AXUIElementCopyAttributeValue.side_effect = self.attr
        self.d.execute.side_effect = AssertionError('unexpected input')
        self.s.report = Mock()

    def page(self):
        n = self.index+1
        image=Image.new('RGB',(960,640),'#f7f9fc')
        draw=ImageDraw.Draw(image)
        draw.text((48,20),'Project thread',font_size=27,fill='#112644')
        draw.rounded_rectangle((165,119,790,508),22,fill=('#ffffff' if n%2 else '#d1effe'),outline='#adbed1',width=3)
        draw.rectangle((189,148,189+int(575*n/self.pages),180),fill='#2564bd')
        draw.text((240,230),f'Message {n} of {self.pages}',font_size=36,fill='#303750')
        body={3:'Owner Alice',16:'City Paris',32:'Color Violet'}.get(n,f'Update {n*137}')
        draw.text((240,310),body,font_size=43,fill='#112644')
        draw.text((240,407),'End of thread' if n==self.pages else 'Team notes',font_size=26,fill='#455572')
        return image

    def attr(self,node,key,out):
        if node=='area':
            return 0,dict(AXRole='AXScrollArea',AXVerticalScrollBar='bar').get(key)
        if node=='bar':
            return 0,dict(AXMinValue=0,AXMaxValue=self.pages-1,AXValue=self.index).get(key)
        return self.v.sim.attr(node,key,out)

    def post(self, tap, event):
        if event[0]!='wheel':
            assert event[0]==self.d.q.kCGEventMouseMoved
            return
        self.posts.append(event[1])
        self.index=max(0,min(self.pages-1,self.index+(1 if event[1]<0 else -1)))
        self.screen=self.page()

    def capture(self, **kwargs):
        if self.index==self.fail_at and not self.failures:
            self.failures+=1
            raise InterruptedError('Forced interruption of post-scroll observation')
        return self.screen.copy()
