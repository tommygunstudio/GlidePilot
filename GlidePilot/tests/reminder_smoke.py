"""Mac-only manual smoke. Opens a real panel with fictional data, no external calls."""
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[1]))
import tkinter as tk
import tempfile
import time
from unittest.mock import patch
import host
import diagnostics
from app import LivePilot
from proactive import Goal
from pilot_ui import Button
from AppKit import NSWorkspace

def click(name):
    next(c for c in pro.frame.winfo_children() if isinstance(c, Button) and c.text==name).invoke()
    root.update()
    for w in pro.frame.winfo_children():
        if w.winfo_ismapped():
            assert w.winfo_x()>=0 and w.winfo_x()+w.winfo_width()<=398 and w.winfo_y()+w.winfo_height()<=554

def tick():
    root.after_cancel(pro.timer)
    pro.next_tick=0
    pro.tick()
    root.update()
    assert not pro.error and not pro.alert_problem

def front():
    return NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()

root=tk.Tk(className='GlidePilotTest')
root.attributes('-alpha',0.0)
with tempfile.TemporaryDirectory() as tmp, patch.object(host,'DATA',Path(tmp)),patch('providers.exchange',side_effect=AssertionError),patch('proactive_actions.unlocked',return_value=True):
    pilot=LivePilot(root)
    p=pilot.stream
    pro=p.proactive
    pro.show()
    root.update()
    click('Alerts')
    q=pro.store
    for name,key in [('Speak reminders','speech'),('Play chime','chime'),('Floating alert','banner')]:
        click(name)
        assert not getattr(q.alerts,key)
        click(name)
        assert getattr(q.alerts,key)
    with patch('proactive_panel.choose',side_effect=lambda b,opts,select:select(1)):
        click('Repeat · 5 min')
        click('Snooze · 5 min')
    assert q.alerts.snooze==q.alerts.repeat==1
    click('Done')
    click('Watch goals')
    g=Goal('GlidePilot audio test','interval','15','remind','notify')
    q.put(g,time.time()-901)
    g=q.goals[g.uid]
    pid=front()
    with patch.object(diagnostics,'current') as log:
        tick()
        card=pro.alerts.card
        assert card.window.isVisible() and not card.window.isKeyWindow() and front()==pid
        assert card.title.stringValue()==g.text
        print('Settings, native reminder and focus passed',flush=True)
        until=time.monotonic()+10
        while pro.alerts.audio.process and time.monotonic()<until:
            root.update()
            time.sleep(.03)
        played=[event.kwargs.get('kind') for event in log.call_args_list if event.args[0]=='reminder.played']
        print('Local playback:',played,flush=True)
        assert played==['chime','speech'],log.call_args_list
        card.snooze.performClick_(None)
        tick()
        assert not card.window.isVisible() and g.uid in q.snoozes
        q.poll(q.snoozes[g.uid])
        tick()
        assert card.window.isVisible()
        card.dismiss.performClick_(None)
        tick()
        assert not card.window.isVisible() and not g.pending and g.due>time.time()
        assert not p.stop and not q.charges and not pro.full
        print('Native snooze, redelivery and dismissal passed',flush=True)
    pro.close()
    root.destroy()
