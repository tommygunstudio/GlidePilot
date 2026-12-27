import sys,subprocess,tempfile,wave
from pathlib import Path
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[1]))
import numpy as np
from speech import Decoder
def hear(decoder,phrase):
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'speech.wav'
        subprocess.run(['/usr/bin/say','-v','Samantha','-o',str(f),'--file-format=WAVE','--data-format=LEI16@16000',phrase],check=True)
        with wave.open(str(f)) as fp:
            samples=np.pad(np.frombuffer(fp.readframes(fp.getnframes()),'<i2').astype('float32')/32768,(3200,28000))
    decoder.reset()
    for i in range(0,len(samples),640):
        event=decoder.feed(samples[i:i+640],16000)
        if event and event[0]=='final':
            print(phrase,'=>',event[1],flush=True)
            return event[1]
    raise ValueError('No final transcription')

if __name__=='__main__':
    import tkinter as tk
    from unittest.mock import patch
    import time
    import host
    import speech
    from app import LivePilot
    from local_navigation import load_decoder
    from pilot_ui import Button
    import proactive_panel
    d=load_decoder()
    root=tk.Tk(className='GlidePilotTest')
    root.attributes('-alpha',0.0)
    with tempfile.TemporaryDirectory() as tmp,patch.object(host,'DATA',Path(tmp)),patch('providers.exchange',side_effect=AssertionError),patch.object(speech.Microphone,'start'),patch('proactive_panel.jobs.unlocked',return_value=True):
        pilot=LivePilot(root)
        p=pilot.stream
        pro=p.proactive
        pro.show()
        root.update()
        assert pro.frame.winfo_ismapped()
        with patch.object(p,'permission_needed',return_value=False):
            next(c for c in pro.frame.winfo_children() if isinstance(c,Button) and c.text=='Voice goals').invoke()
        root.update()
        mic=pro.listener
        assert mic is not None
        def say(phrase):
            transmit(hear(d,phrase))
        def transmit(words,event='final'):
            mic.events.put((event,words,mic.revision))
            root.after_cancel(pro.voice_timer)
            pro.poll_voice(mic)
            root.update()
            print(pro.voice_text.get('1.0','end-1c')[:165],flush=True)
        say('Remind me in one minute to drink water')
        preview=pro.voice_text.get('1.0','end-1c')
        assert 'drink water' in preview and 'save reminder' in preview
        transmit('miss gold')
        transmit(True,'gap')
        assert pro.voice_text.get('1.0','end-1c')==preview
        confirm,cancel=pro.review_buttons
        assert all(b.winfo_ismapped() for b in (confirm,cancel))
        assert pro.voice_text.winfo_y()+pro.voice_text.winfo_height()<confirm.winfo_y()
        cancel.invoke()
        assert not pro.voice_dialog.pending and not pro.store.goals
        transmit('remind me ten minutes to stretch')
        transmit('confirm go')
        transmit('confirm goal')
        assert len(pro.store.goals)==1
        transmit('delete goal stretch')
        pro.review_buttons[0].invoke()
        assert not pro.store.goals
        say('Remind me in two minutes to stretch')
        assert not pro.store.goals
        say('Confirm goal')
        g=next(iter(pro.store.goals.values()))
        assert g.text=='stretch'
        say('List goals')
        say('Reschedule goal one to in one minute')
        say('Confirm goal')
        new=pro.store.goals[g.uid]
        assert new.due<g.due
        say('Pause goal one')
        say('Confirm goal')
        assert pro.store.goals[g.uid].state=='paused'
        say('Resume goal one')
        say('Confirm goal')
        new=pro.store.goals[g.uid]
        assert new.state=='ready'
        p.escape()
        assert mic.stop.is_set() and pro.listener is None and p.page is p.home
        print('Waiting for real clock until',time.ctime(new.due),flush=True)
        while not new.pending and time.time()<new.due+9:
            root.update()
            time.sleep(.05)
        assert new.pending and pro.badge=='1 due' and not pro.store.charges
        print('Reminder due at',time.ctime(),pro.badge,'no paid runs',flush=True)
        pro.close()
        root.destroy()
