"""Passive cards in overview, detail and multi-display layouts."""
import unittest
from PIL import Image

from display_map import DesktopMap
import guide_cards as cards
import view_guidance
from visual_loop import View


class Cards(unittest.TestCase):
    def test_strict_formats(self):
        for text in ('bars|title|a=nan|b=2','bars|x|a=-1|b=1','bars|title|a=1',
                     'palette|x|#123456|file:///tmp/x','crop|x|1001 2','crop|x|2 0',
                     'crop|x|1 2|3','image|x|https://example.org','note|x|abc',
                     'palette|x'+'|#FFFFFF'*7,'bars||a=1|b=2'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                view_guidance.parse(dict(kind='replace_preview',x=100,y=200,text=text))
        for text in ('a|b|c',' |data','x|','x'*49+'|a','x|'+'a'*241,'a|b\nc'):
            with self.assertRaises(ValueError):
                view_guidance.parse(dict(kind='show_card',x=100,y=200,text=text))

    def test_stacking_and_edges(self):
        for left, bottom in ((-1440,200),(0,-1200),(0,0)):
            for x,y in ((0,0),(700,400),(1440,900)):
                occupied = []
                for _ in range(4):
                    frame = cards.position((left+x,bottom+y), None, (left,bottom,1440,900),
                                           (352,180), occupied)
                    a,b,w,h = frame
                    self.assertTrue(left<=a<=left+1440-w and bottom<=b<=bottom+900-h)
                    self.assertFalse(a<=left+x<=a+w and b<=bottom+y<=b+h)
                    for l,t,u,v in occupied:
                        self.assertTrue(a+w<=l or a>=l+u or b+h<=t or b>=t+v)
                    occupied.append(frame)

    def test_snapshot_clips_at_display_boundary_and_skips_overlay(self):
        from annotation_image import Layer
        scope = DesktopMap(((1,False,(-1920,0,1920,1080)),(2,True,(0,0,1600,900))))
        image = scope.compose({1:Image.new('RGB',(10,10),'red'),2:Image.new('RGB',(10,10),'blue')})
        layer = Layer(1,(-1920,0,1920,1080),Image.new('RGBA',(12,12),'green'))
        view = View(0,image,(),None,scope=scope,layers=(layer,))
        card = cards.parse('show_preview','crop | Close-up | 200 120')
        result, size = cards.snapshot(card,view,dict(x=540,y=400,app='Screen'),scope.layout[0])
        self.assertEqual(result.data[0].getcolors()[0][1], (255,0,0))
        self.assertEqual(len(result.data[0].getcolors()),1)
        self.assertTrue(350 < size[0] < 400)
        self.assertLessEqual(result.data[0].width,900)

    def test_snapshot_detail_crop(self):
        scope = DesktopMap(((1,True,(0,0,2000,800)),))
        view = View(0,Image.new('RGB',scope.size,'red'),(),None,(200,200,250,500),
                    Image.new('RGB',(500,400),'blue'),scope=scope)
        preview, size = cards.snapshot(cards.parse('show_preview','crop | Map | 400 200'),view,
                                       dict(x=500,y=500,app='Detail'),scope.layout[0])
        self.assertEqual(size,(200,80))
        self.assertEqual(preview.data[0].getpixel((0,0)),(0,0,255))
