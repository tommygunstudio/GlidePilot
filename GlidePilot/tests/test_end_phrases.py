import unittest
import intent
import claude_worker


class Ending(unittest.TestCase):
    def test_polite_disconnects(self):
        positive=('End and mute','You can end and mute','Yeah, end and mute',
                  'Yes, end and mute','Thanks, end and mute','Alright, end the session',
                  "I'm done, end and mute",'Yep, end and mute','Thank you, end and mute',
                  'Right, end and mute','Great, end and mute',"That's all, end and mute",
                  'Please go ahead and stop sharing my screen')
        negative=("don't end and mute","why can't you end and mute",
                  "not yet, don't end the session","type end and mute",
                  "end the call in Zoom","mute the video","stop the recording",
                  "yeah, don't end and mute","end and mute the video","I'm done",
                  "thanks","stop","stop the video","please mute the tab")
        for expected,phrases in ((True,positive),(False,negative)):
            for value in phrases:
                with self.subTest(value=value):
                    self.assertEqual(intent.boundary(value)=='mute',expected)
                    self.assertEqual(claude_worker.end_sharing(value),expected)
