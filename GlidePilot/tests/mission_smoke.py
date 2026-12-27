"""Mac native dashboard and scheduler smoke. No desktop input, keys or network."""
import sys,time,tempfile,tkinter as tk
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,sys.argv[1] if len(sys.argv)>1 else str(Path(__file__).resolve().parents[1]))
import host
from app import LivePilot
from pilot_ui import Button
import proactive_panel as ui
import proactive_actions as jobs
from missions import SORTED
from proactive import Goal


def button(name):
    return next(w for w in pro.frame.winfo_children() if isinstance(w,Button) and w.text==name)


def page():
    root.update()
    titles=[]
    for w in pro.frame.winfo_children():
        if w.winfo_ismapped():
            assert (0<=w.winfo_x() and w.winfo_x()+w.winfo_width()<=398 and
                    0<=w.winfo_y() and w.winfo_y()+w.winfo_height()<=554),(w,w.place_info())
            if isinstance(w,Button):
                titles.append(w.text)
    print(pro.view,titles,flush=True)


def until(test):
    end=time.monotonic()+16
    while not test():
        root.update()
        time.sleep(.04)
        assert not pro.error,pro.error
        assert time.monotonic()<end,(pro.view,pro.badge)


if __name__=='__main__':
    root=tk.Tk(className='GlidePilotTest')
    root.attributes('-alpha',0.0)
    with tempfile.TemporaryDirectory() as tmp,patch.object(host,'DATA',Path(tmp)),\
         patch('providers.exchange',side_effect=AssertionError('No remote calls')),\
         patch.object(jobs,'unlocked',return_value=True),\
         patch.object(ui.messagebox,'askokcancel',return_value=True),\
         patch.object(ui.messagebox,'showwarning',side_effect=AssertionError),\
         patch.object(ui.filedialog,'askdirectory',return_value=str(Path(tmp)/'demo')):
        folder=Path(tmp)/'demo'
        folder.mkdir()
        app=LivePilot(root)
        p=app.stream
        pro=p.proactive
        pro.show()
        page()
        assert not pro.full
        button('Full autonomy · until quit').invoke()
        button('Missions').invoke()
        page()
        button('New mission').invoke()
        page()
        next(w for w in pro.frame.winfo_children() if isinstance(w,tk.Text)).insert('end','Read a title')
        # Exercise the real chooser, including focus and delayed Tk events.
        def pick(name, option):
            origin=button(name)
            origin.invoke()
            root.update()
            panel=next(w for w in pro.frame.winfo_children() if isinstance(w,tk.Frame))
            row=next(w for w in panel.winfo_children() if isinstance(w,Button) and w.text==option)
            row.event_generate('<ButtonPress-1>',x=10,y=10)
            row.event_generate('<ButtonRelease-1>',x=10,y=10)
            root.update()
            assert not panel.winfo_exists()
        for _ in range(10):
            pick('Autonomy · Ask first','Automatic')
            pick('Autonomy · Automatic','Ask first')
        pick('Autonomy · Ask first','Cancel')
        assert button('Autonomy · Ask first')
        assert next(w for w in pro.frame.winfo_children() if isinstance(w,tk.Text)).get('1.0','end-1c')=='Read a title'
        print('Real picker toggled 20 times and cancelled with draft preserved',flush=True)
        button('Save goal').invoke()
        page()
        assert pro.store.goals[pro.selected].pending and button('Approve & run')
        button('Back').invoke()
        button('Sort copies').invoke()
        page()
        button('Choose folder…').invoke()
        pick('Autonomy · Ask first','Automatic')
        button('Save goal').invoke()
        page()
        g=pro.store.goals[pro.selected]
        assert g.action=='organize' and g.target==g.value==str(folder) and g.mode=='auto'
        button('Back').invoke()
        page()
        button('Return Home').invoke()
        (folder/'demo.txt').write_text('This is disposable test data.')
        until(lambda:bool(pro.running))
        page()
        until(lambda:not pro.running)
        assert p.page is p.home
        assert g.work.complete and g.history and len(g.work.proofs)==3,g
        assert (folder/SORTED/'Documents'/'demo.txt').read_bytes()==(folder/'demo.txt').read_bytes()
        assert not pro.store.charges
        print('Native dispatch and content verification passed',flush=True)
        pro.show()
        for i in range(4):
            pro.store.put(Goal('Test '+str(i),'daily','08:00','mission','ask'),time.time())
        button('Missions').invoke()
        page()
        button('Next').invoke()
        page()
        button('Previous').invoke()
        pro.detail(g.uid)
        page()
        assert 'content hashes matched' in next(w for w in pro.frame.winfo_children() if isinstance(w,tk.Text)).get('1.0','end')
        pro.close()
        root.destroy()
