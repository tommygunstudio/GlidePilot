import os,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tkinter as tk
from unittest.mock import patch
from app import LivePilot
import proactive_panel as ui
import proactive_actions as jobs
import host
from pilot_ui import Button
from proactive import Goal
def button(name):
    return next(c for c in pro.frame.winfo_children() if isinstance(c, Button) and c.text==name)
def mapped():
    root.update()
    for w in pro.frame.winfo_children():
        if w.winfo_ismapped():
            assert w.winfo_x()>=0 and w.winfo_x()+w.winfo_width()<=398 and w.winfo_y()+w.winfo_height()<=554,(w,w.place_info())
root=tk.Tk(className='GlidePilotTest')
root.attributes('-alpha',0.0)
with tempfile.TemporaryDirectory() as tmp, patch.object(host,'DATA',Path(tmp)),patch('providers.exchange',side_effect=AssertionError):
    pilot=LivePilot(root)
    p=pilot.stream
    pro=p.proactive
    assert not pro.full and not pro.store.enabled and not pro.store.goals
    p.switch(p.settings)
    root.update()
    p.session_menu.invoke('Proactive Mode')
    mapped()
    assert p.page is pro.frame
    button('New goal').invoke()
    mapped()
    next(c for c in pro.frame.winfo_children() if isinstance(c,tk.Text)).insert('1.0','Test goal')
    button('Save goal').invoke()
    mapped()
    g=next(iter(pro.store.goals.values()))
    assert g.text=='Test goal'
    button('Watch goals').invoke()
    with patch.object(ui.messagebox,'askokcancel',return_value=True):button('Full autonomy · until quit').invoke()
    assert pro.full and pro.store.enabled
    pro.detail(g.uid)
    mapped()
    button('Pause goal').invoke()
    assert g.state=='paused'
    pro.detail(g.uid)
    button('Resume goal').invoke()
    g=pro.store.goals[g.uid]
    assert g.state=='ready'
    print('Settings, goal editor, pause, resume and layout passed',flush=True)
    folder=Path(tmp)/'example'
    folder.mkdir()
    (folder/'Test note.txt').write_text('private')
    job=Goal('Report files','change',str(folder),'digest','auto',str(folder))
    pro.store.put(job,time.time())
    (folder/'New.txt').write_text('fictional')
    os.utime(folder,(time.time()+2,time.time()+2))
    p.switch(p.home)
    def tick():
        root.after_cancel(pro.timer)
        pro.next_tick=0
        pro.tick()
        root.update()
    with patch.object(jobs,'unlocked',return_value=True):
        tick()
        assert p.goal_running()
        p.start(False)
        assert not p.stop
        for i in range(60):
            time.sleep(.03)
            tick()
            if not p.goal_running():break
    assert p.page is p.home
    row=pro.store.goals[job.uid]
    assert len(row.history)==1 and 'New.txt' in row.history[0][-1] and 'fictional' not in row.history[0][-1],row
    print('Real local folder event, automatic report and Live exclusion passed',flush=True)
    pro.show()
    pro.detail(row.uid)
    mapped()
    pro.close()
    root.destroy()
