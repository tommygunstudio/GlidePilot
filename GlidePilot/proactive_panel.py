"""Single-window Mac scheduler. Only the Tk thread can authorize a run."""
from dataclasses import replace
from datetime import datetime
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import host
import diagnostics
from pilot_ui import BG, PANEL, LIGHT, MINT, MUTED, WARN, PAD, INNER, Button, label, font
from proactive import Queue, Goal, MODES, ACTIONS, TRIGGERS, CAPS
import proactive_actions as jobs
from proactive import MINUTES
from missions import KINDS, AI, SCREEN, Work
from reminder_alerts import Alerts

MENU = 'Proactive Mode'
DISCLOSURE = {
    'mission': 'Paid · Terra gets all displays and can click, type and send. Up to 9 calls per run and 2 follow-ups.',
    'organize': 'Local · Copy visible files by type into GlidePilot Sorted. Keeps originals. Up to 200 files and 256 MiB.',
    'remind': 'Local reminder. Choose voice, sound and banner under Alerts.',
    'digest': 'Lists recent filenames, sizes and dates locally. No file contents or uploads.',
    'shortcut': 'Runs this Apple Shortcut as you, including any sharing, charges or changes it makes.',
    'brief': 'Paid · OpenAI gets the goal and first 12 KB of the optional text file. One Terra call.',
    'desktop': 'Paid · OpenAI gets the goal and all screens. Can click, type and send in private apps. Up to 9 Terra calls.',
}
HINTS = {'now':'Once · When eligible', 'once':'Local date and time · YYYY-MM-DD HH:MM', 'daily':'Local time · HH:MM',
         'interval':'Minutes · 15 to 10080', 'front':'Exact app name · e.g. Safari',
         'change':'Watch modification time · top level only'}


def front_app():
    from AppKit import NSWorkspace
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    return str(app.localizedName() or '') if app else ''


def date(t):
    return datetime.fromtimestamp(t).strftime('%d %b %H:%M')


def text_box(parent, y, h, text, editable=False):
    box = tk.Text(parent, bg=PANEL, fg=LIGHT, font=font(13), insertbackground=MINT,
                  padx=10, pady=7, wrap='word', bd=0, highlightthickness=0,
                  exportselection=False, undo=editable)
    box.place(x=PAD, y=y, width=INNER, height=h)
    box.insert('1.0', text)
    if not editable:
        box.configure(state='disabled')
    return box


def button(parent, text, fn, y, x=0, w=INNER, style='secondary', tail=''):
    b = Button(parent, text, fn, w, 36, style=style, tail=tail)
    b.place(x=PAD+x, y=y)
    return b


def caption(parent, text, y, h=24, color=MUTED):
    v = label(parent, text, 12, color, wraplength=INNER)
    v.place(x=PAD, y=y, width=INNER, height=h)
    return v


def choose(btn, values, select):
    # Aqua can invoke a native menu item at idle, after tk_popup returns.
    # Use ordinary in-panel controls. Keep the draft widgets alive underneath.
    panel = tk.Frame(btn.master, bg=BG)
    panel.place(x=0, y=0, relwidth=1, relheight=1)
    items = list(values.items())

    def finish(key=None):
        if not panel.winfo_exists():
            return
        panel.destroy()
        btn.focus_set()
        if key is not None:
            select(key)

    def page(start):
        for child in panel.winfo_children():
            child.destroy()
        caption(panel, btn.text, 8, 52, LIGHT)
        controls = [button(panel, name, lambda k=key:finish(k), 70+44*i, style='row')
                    for i,(key,name) in enumerate(items[start:start+9])]
        if start:
            controls.append(button(panel, 'Previous', lambda:page(start-9), 489, 0, 105))
        controls.append(button(panel, 'Cancel', finish, 489, 120, 110))
        if start+9 < len(items):
            controls.append(button(panel, 'Next', lambda:page(start+9), 489, 245, 105))
        for i,control in enumerate(controls):
            control.bind('<Escape>', lambda e:finish() or 'break')
            for key,delta in (('<Tab>',1),('<Down>',1),('<Shift-Tab>',-1),('<Up>',-1)):
                target = controls[(i+delta)%len(controls)]
                control.bind(key, lambda e,b=target:b.focus_set() or 'break')
        controls[0].focus_set()

    page(0)
    return panel


class Proactive:
    def __init__(self, p):
        self.p = p
        self.frame = tk.Frame(p.frame, bg=BG)
        self.listener = None
        self.alerts = Alerts()
        self.alert_problem = False
        self.running = None
        self.full = False
        self.view = 'list'
        self.offset = 0
        self.mission_offset = 0
        self.messages = queue.SimpleQueue()
        self.next_tick = 0
        self.error = ''
        self.update = ''
        self.store = None
        try:
            self.store = Queue(host.DATA/'Proactive'/'goals.json')
        except Exception:
            self.error = 'Goals unavailable. Check for a second instance or damaged storage.'
        self.timer = p.win.after(1000, self.tick)

    @property
    def badge(self):
        if self.error:
            return 'Check goals'
        if self.running:
            return 'Running'
        if not self.store.enabled:
            return ''
        if self.alert_problem:
            return 'Check alerts'
        if any(g.action in KINDS and g.state=='blocked' for g in self.store.goals.values()):
            return 'Check mission'
        n = sum(bool(g.pending) and g.uid not in self.store.snoozes for g in self.store.goals.values())
        if n:
            return f'{n} due'
        return self.update or ('Autonomous' if self.full else 'Watching')

    def close(self):
        self.stop_voice()
        self.alerts.close()
        self.p.win.after_cancel(self.timer)
        if self.running:
            self.running.set()
        if self.store:
            self.store.close()

    def cancel(self):
        self.full = False
        if self.running:
            self.running.set()
            self.progress.configure(text='Stopping… Check any changes already made.')

    def fail(self):
        self.cancel()
        self.error = 'Goals stopped. Check storage and restart GlidePilot.'
        self.p.notice_text(self.error, True)

    def persist(self, fn):
        try:
            fn()
            return True
        except ValueError as exc:
            messagebox.showwarning(MENU, str(exc), parent=self.p.win)
        except OSError:
            self.fail()
            self.show()
        return False

    def refresh_due(self):
        p = self.p
        if p.page is self.frame and self.view == 'list':
            self.show()
        elif p.page is self.frame and self.view == 'missions':
            self.missions()
        elif p.page is self.frame and self.view == 'detail' and self.selected in self.store.goals:
            self.detail(self.selected)
        elif p.page is p.home:
            p.hint()

    def deliver(self, now):
        q, p = self.store, self.p
        if not q or self.error or not q.enabled:
            self.alerts.suspend()
            return
        if not any(g.pending and g.action=='remind' for g in q.goals.values()):
            self.alerts.sync(q,now,False)
            return
        allowed = not (vars(p).get('quick_busy') or p.stop or p.agent or self.listener or self.running or p.typing_cancel) and jobs.unlocked()
        if allowed and self.alerts.action(q,now):
            self.refresh_due()
        self.alerts.sync(q,now,allowed)
        if self.alerts.audio.failed:
            self.alert_problem = True

    def tick(self):
        p, q = self.p, self.store
        try:
            if self.running and not self.messages.empty():
                uid, ok, result = self.messages.get_nowait()
                if isinstance(result, Work):
                    # Worker waits for the UI writer to persist each checkpoint
                    # before it may take another action. Never replay on failure.
                    if not self.running.is_set():
                        try:
                            q.checkpoint(uid,result)
                            self.progress.configure(text=f'{len(result.proofs)}/{len(result.steps)} verified')
                            self.progress_text.configure(state='normal')
                            self.progress_text.delete('1.0','end')
                            self.progress_text.insert('1.0',result.display())
                            self.progress_text.configure(state='disabled')
                            ok.set()
                        except Exception:
                            self.running.set()
                            raise
                    return
                if self.running.is_set():
                    ok, result = False, 'Stopped. Check any partial changes before resuming.'
                self.running = None
                q.finish(uid, time.time(), ok, result)
                self.update = ('Follow-up set' if q.goals[uid].work.follow else
                               'Report ready' if ok else 'Check goal')
                if p.page is self.frame:
                    if self.automatic:p.switch(p.home)
                    else:
                        self.detail(uid)
                        if self.restore_window:
                            p.restore_controls('menu')
                p.hint()
            now = time.time()
            if self.error or not q.enabled or self.running or time.monotonic() < self.next_tick:
                return
            self.next_tick = time.monotonic()+5
            before = q.revision
            front = front_app() if any(g.trigger=='front' for g in q.goals.values()) else ''
            due = {g.uid for g in q.goals.values() if g.pending}
            q.poll(now, front)
            if q.revision != before:
                self.refresh_due()
                if any(g.pending and g.uid not in due and g.action!='remind' for g in q.goals.values()):
                    p.win.bell()
            if not self.full or not self.idle() or p.page is not p.home or not jobs.unlocked():
                return
            for g in sorted(q.goals.values(), key=lambda item:item.pending):
                # A notification must remain visible until the user acknowledges it.
                if g.action == 'remind' or not g.available(now):
                    continue
                if g.action in SCREEN and not p.actions.get():
                    continue
                if g.action in AI and (not p.key.get().strip() or q.used(now)>=q.cap):
                    continue
                self.start(g.uid, manual=False)
                break
        except Exception:
            self.fail()
        finally:
            alerts = getattr(self,'alerts',None)
            if alerts:
                try:
                    self.deliver(time.time())
                except OSError:
                    if q and q.fault:
                        self.fail()
                    self.alert_problem = True
                except Exception as exc:
                    if not self.alert_problem:
                        diagnostics.current('reminder.failed',exc=exc)
                    # A missing audio device or failed panel must never disable scheduling.
                    self.alert_problem = True
            fast = self.running or (alerts and (alerts.audio.process or alerts.events or
                                   (alerts.card and alerts.card.last)))
            self.timer = p.win.after(250 if fast else 1000, self.tick)

    def idle(self):
        p = self.p
        return not (vars(p).get('quick_busy') or p.stop or p.agent or p.typing_cancel or self.running or p.provider.testing
                    or p.win.grab_current())

    def start(self, uid, manual=True):
        p, q = self.p, self.store
        if not self.idle() or self.error or not q.enabled or not jobs.unlocked():
            return
        g = q.goals[uid]
        if not manual and not self.full:
            return
        if g.action in SCREEN and not p.actions.get():
            messagebox.showinfo(MENU, 'Enable Control my Mac on the home screen first.', parent=p.win)
            return
        key = p.key.get().strip() if g.action in AI else ''
        if g.action in AI and not key:
            messagebox.showinfo(MENU, 'Enter an OpenAI key in Settings.', parent=p.win)
            return
        driver = p.p.mac_driver() if g.action in SCREEN else None
        direct = p.model_chat.get()
        if not self.persist(lambda:q.claim(uid, time.time(), manual=manual)):
            return
        self.alerts.suspend()
        self.running = stop = threading.Event()
        self.automatic = not manual
        self.clear('Running mission' if g.action in KINDS else 'Running goal')
        caption(self.frame, ACTIONS[g.action], 95, 40, MINT)
        self.progress = caption(self.frame, DISCLOSURE[g.action], 144, 90, LIGHT)
        if g.action in KINDS:
            self.progress.place_configure(y=137,height=64)
            self.progress_text=text_box(self.frame,210,176,g.text)
        caption(self.frame, 'Mic off · Press Escape twice to stop desktop work. Stopping also turns off full autonomy.', 390, 72)
        button(self.frame, 'Stop task', self.cancel, 468, style='stop')
        p.switch(self.frame)
        self.view = 'running'
        self.restore_window = bool(manual and g.action in SCREEN and p.p.bar)
        if self.restore_window:
            p.p.bar.withdraw()
        def publish(work):
            ack=threading.Event()
            self.messages.put((uid,ack,work))
            limit=time.monotonic()+10
            while not ack.wait(.05):
                jobs.check(stop)
                if time.monotonic()>=limit:
                    raise jobs.Blocked('Could not save progress. Check the last step.')
            jobs.check(stop)

        snapshot=replace(g)
        def worker():
            try:
                result = jobs.run(snapshot, stop, key, driver, direct, publish)
                self.messages.put((uid, True, result))
            except jobs.Blocked as exc:
                self.messages.put((uid, False, str(exc)))
            except Exception:
                self.messages.put((uid, False, 'Could not finish. Check access, input or provider. No automatic retry.'))
        threading.Thread(target=worker, daemon=True, name='GlidePilot goal').start()

    def clear(self, title, back=None):
        for child in self.frame.winfo_children():
            child.destroy()
        label(self.frame, title, 18, LIGHT, True).place(x=PAD, y=20)
        if back:
            button(self.frame, 'Back', back, 13, 269, 81)

    def show(self):
        p, q = self.p, self.store
        if p.stop or p.agent or p.typing_cancel or p.page is p.editor or self.running:
            return
        self.stop_voice()
        self.view = 'list'
        self.update = ''
        self.clear(MENU, lambda:p.switch(p.home))
        p.switch(self.frame)
        if self.error:
            caption(self.frame, self.error, 90, 100, WARN)
            return
        button(self.frame,'Alerts',self.alert_settings,13,181,80)
        button(self.frame,'Watch goals',self.toggle,61,style='row',tail='switch').effect(on=q.enabled)
        button(self.frame,'Full autonomy · until quit',self.autonomy,104,style='row',tail='switch').effect(on=self.full)
        caption(self.frame, 'Automatic goals run from Home, even when hidden.' if self.full else
                'Goals wait for review. No background AI calls.', 152, 32, WARN if self.full else MUTED)
        if self.alert_problem:
            caption(self.frame,'Check reminder output in Alerts.',152,32,WARN)
        cap = button(self.frame, f'AI runs · {q.used(time.time())} of {q.cap} per 24 hours',
                     lambda:choose(cap, {k:f'{k} AI runs per 24 hours' for k in CAPS}, self.limit),
                     188, style='row', tail='down')
        items = sorted(q.goals.values(), key=lambda g:(not g.pending, g.pending or g.due or float('inf')))
        self.offset = min(self.offset, max(0,(len(items)-1)//4*4))
        if not items:
            caption(self.frame, 'No goals yet. Schedule a briefing or run a Shortcut when a folder changes.', 270, 95)
        for i, g in enumerate(items[self.offset:self.offset+4]):
            status = ('Snoozed '+datetime.fromtimestamp(q.snoozes[g.uid]).strftime('%H:%M:%S')
                      if g.uid in q.snoozes else 'Due') if g.pending else (date(g.due) if g.due and g.state=='ready'
                     else TRIGGERS[g.trigger] if g.state=='ready' else g.state.title())
            button(self.frame, status+' · '+' '.join(g.text.split()), lambda uid=g.uid:self.detail(uid),
                   236+i*45, style='row', tail='next')
        button(self.frame, 'Missions', self.missions,420,111,128)
        if len(items)>4:
            button(self.frame, 'Previous', lambda:self.page(-4), 420, 0, 100)
            button(self.frame, 'Next', lambda:self.page(4), 420, 250, 100)
        button(self.frame, 'New goal', self.edit, 466, 0, 167, 'start')
        button(self.frame, 'Voice goals', self.listen, 466, 177, 173, 'secondary')
        button(self.frame, 'Live goals · Mic only · Paid · 60s', self.start_live, 510)

    def mission_state(self,g,now):
        q=self.store
        if g.state=='blocked':return 'Needs review'
        if g.state=='paused':return 'Paused'
        if g.state=='done':return 'Verified' if g.work.complete else 'Closed'
        if g.state=='running':return 'Running'
        if not q.enabled:return 'Watch goals off'
        if g.pending:
            if g.mode!='auto' or now-g.pending>900:return 'Approve & run'
            if not self.full:return 'Autonomy off'
            if g.action in SCREEN and not self.p.actions.get():return 'Control off'
            if g.action in AI and q.used(now)>=q.cap:return 'AI limit'
            if g.action in AI and not self.p.key.get().strip():return 'API key needed'
            if not g.available(now):return 'Cooling down'
            return 'Queued for Home'
        if g.work.follow:return 'Follow-up '+date(g.work.follow)
        if g.due:return 'Next '+date(g.due)
        return 'Watching'

    def missions(self,delta=0):
        self.view='missions'
        self.clear('Missions',self.show)
        f,q=self.frame,self.store
        now=time.time()
        rows=sorted((g for g in q.goals.values() if g.action in KINDS),
                    key=lambda g:(g.state!='blocked',not g.pending,g.state=='done',g.work.follow or g.due or float('inf')))
        self.mission_offset=pos=max(0,min(self.mission_offset+delta, max(0,(len(rows)-1)//4*4)))
        caption(f, f'{len(rows)} missions · {sum(g.state=="blocked" or bool(g.pending) for g in rows)} need attention · '
                f'{q.used(now)}/{q.cap} AI runs',56,30,MINT)
        caption(f,'Return Home to run automatic work. Select a mission to review its plan, evidence or next check.',88,48)
        if not rows:
            caption(f,'Choose an outcome. A desktop mission plans steps and checks the result. Sort copies organizes a folder locally, keeping your originals.',165,118,LIGHT)
        for i,g in enumerate(rows[pos:pos+4]):
            y=142+60*i
            button(f,' '.join(g.text.split()),lambda uid=g.uid:self.detail(uid),y,style='row',tail='next')
            count=f'{len(g.work.proofs)}/{len(g.work.steps)}' if g.work.steps else 'Not started'
            caption(f,self.mission_state(g,now)+' · '+count+' · '+MODES[g.mode],y+36,23,
                    WARN if g.pending or g.state=='blocked' else MUTED)
        if len(rows)>4:
            button(f,'Previous',lambda:self.missions(-4),384,0,108)
            caption(f,f'{pos//4+1} / {(len(rows)+3)//4}',384,36).place_configure(x=PAD+120,width=110)
            button(f,'Next',lambda:self.missions(4),384,242,108)
        button(f,'New mission',lambda:self.edit(Goal('','now','','mission','ask')),436,0,170,'start')
        button(f,'Sort copies',lambda:self.edit(Goal('Keep copies sorted by type','change','','organize','ask')),436,180,170)
        button(f,'Return Home',lambda:self.p.switch(self.p.home),490)

    def alert_settings(self):
        self.view = 'alerts'
        self.clear('Reminder alerts',self.show)
        f, q = self.frame, self.store
        def change(key,value):
            q.alerts = replace(q.alerts,**{key:value})
            self.alerts.audio.failed = self.alert_problem = False
            if self.persist(q.save):
                self.alert_settings()
        for i,(name,key) in enumerate((('Speak reminders','speech'),('Play chime','chime'),
                                      ('Floating alert','banner'))):
            value = getattr(q.alerts,key)
            button(f,name,lambda k=key,v=value:change(k,not v),68+i*47,
                   style='row',tail='switch').effect(on=value)
        for i,(title,key) in enumerate((('Repeat','repeat'),('Snooze','snooze'))):
            options = {n:f'{n} min' for n in MINUTES}
            if key=='repeat':
                options = {0:'Off', **options}
            btn = button(f,title+' · '+options[getattr(q.alerts,key)],214+i*47,
                         None,style='row',tail='down')
            btn.command = lambda b=btn,k=key,opts=options:choose(b,opts,lambda n:change(k,n))
        caption(f,'On this Mac · No API charges. Spoken reminders read your text aloud, even when Live replies are off.',307,58)
        caption(f,'Keep GlidePilot open and Watch goals on. Alerts wait during sharing, microphone use and desktop sessions, or while the Mac is locked.',370,71)
        if self.alert_problem:
            caption(f,'Check Mac audio and the alert panel.',446,42,WARN)
        elif not (q.alerts.banner or q.alerts.speech or q.alerts.chime):
            caption(f,'All alerts off. Only the due count will change.',446,42,WARN)
        button(f,'Done',self.show,502,style='start')

    def start_live(self):
        if self.listener or self.error or not self.idle():
            return
        if messagebox.askokcancel('Start a paid voice session?',
                'OpenAI Live and Terra receive your microphone speech and requested goal details for up to '
                '60 seconds. No screen sharing or desktop tools. Changes require separate spoken confirmation. '
                'Use End & mute to stop sooner.',parent=self.p.win):
            self.p.start(False,goals_only=True)

    def page(self, delta):
        self.offset = max(0, self.offset+delta)
        self.show()

    def toggle(self):
        q = self.store
        q.enabled = not q.enabled
        self.full = False
        if self.persist(q.save):
            self.show()

    def autonomy(self):
        if not self.full and not messagebox.askokcancel('Enable full autonomy until quit?',
                'Automatic goals can run without prompts, including recent due tasks. Shortcuts may make changes. '
                'Sort copies writes files in the chosen folder. AI briefs send selected text. Missions can schedule two paid follow-ups per occurrence. With Control my Mac on, desktop goals and missions send all screens to OpenAI '
                'and can click, type and send in private apps. Paid AI limits count runs, not dollars. '
                'Live stays off. Use the plane menu to stop.', parent=self.p.win):
            return
        self.full = not self.full
        if self.full:
            self.store.enabled = True
        if self.persist(self.store.save):
            self.show()

    def limit(self, value):
        self.store.cap = value
        if self.persist(self.store.save):
            self.show()

    def detail(self, uid):
        g = self.store.goals[uid]
        if self.view!='detail':
            self.from_missions=self.view=='missions'
        self.view = 'detail'
        self.selected = uid
        self.clear('Mission details' if g.action in KINDS else 'Goal details',
                   self.missions if self.from_missions else self.show)
        status = ('Snoozed until '+datetime.fromtimestamp(self.store.snoozes[uid]).strftime('%H:%M:%S')
                  if uid in self.store.snoozes else 'Due '+date(g.pending) if g.pending else
                  'Next '+date(g.due) if g.due and g.state=='ready' else g.state.title())
        if g.action in KINDS:
            status=self.mission_state(g,time.time())
        caption(self.frame, status+' · '+MODES[g.mode], 60, 26, MINT)
        rows = [g.text, TRIGGERS[g.trigger]+' · '+g.value, ACTIONS[g.action]+'  '+g.target,
                DISCLOSURE[g.action], 'Recent activity']
        rows += [date(t)+' · '+state+'\n'+report for t,state,report in g.history]
        if g.action in KINDS:
            if g.work.steps:
                rows.insert(1,g.work.display())
            if g.state=='blocked' and g.history:
                rows.insert(1,'Needs review · '+g.history[0][2])
        text_box(self.frame, 92, 284, '\n\n'.join(rows))
        if g.action in KINDS and not self.store.enabled and g.state=='ready':
            button(self.frame,'Enable Watch goals for all',self.toggle,389,style='start')
        elif g.pending:
            if g.action == 'remind' and self.store.enabled:
                button(self.frame,f'Snooze {self.store.alerts.snooze} min',lambda:self.snooze(uid),389,0,200,'start')
            elif g.mode != 'notify' and self.store.enabled:
                button(self.frame, 'Approve & run', lambda:self.start(uid), 389, 0, 200, 'start')
            else:
                label(self.frame, 'Alert only' if g.mode=='notify' else 'Watching off',13,WARN).place(x=PAD,y=399)
            button(self.frame, 'Dismiss', lambda:self.skip(uid), 389, 210, 140)
        elif g.trigger == 'once' and g.state in ('paused','blocked') and g.due <= time.time() and not g.work.follow:
            button(self.frame, 'Reschedule…', lambda:self.edit(g), 389)
        elif g.state != 'done':
            button(self.frame, 'Pause goal' if g.state=='ready' else 'Resume goal',
                   lambda:self.pause(g), 389)
        button(self.frame, 'Edit', lambda:self.edit(g), 439, 0, 170)
        button(self.frame, 'Delete', lambda:self.delete(g), 439, 180, 170)
        if g.action in KINDS:
            button(self.frame,'All goals',self.show,490,0,170)
            button(self.frame,'Return Home',lambda:self.p.switch(self.p.home),490,180,170)
        else:
            button(self.frame, 'All goals', self.show, 490)

    def snooze(self, uid):
        if self.persist(lambda:self.store.snooze(uid,time.time())):
            self.show()

    def skip(self, uid):
        if self.persist(lambda:self.store.skip(uid,time.time())):
            self.show()

    def pause(self, g):
        if g.state == 'ready':
            g.state = 'paused'
            ok = self.persist(self.store.save)
        else:
            ok = self.persist(lambda:self.store.put(g,time.time(),front_app(),resume=True))
        if ok:
            self.show()

    def delete(self, g):
        if messagebox.askyesno(MENU,'Delete this goal and its local reports?',parent=self.p.win):
            del self.store.goals[g.uid]
            if self.persist(self.store.save):
                self.show()

    def edit(self, goal=None):
        self.view = 'edit'
        self.clear('Edit goal' if goal else 'New goal', self.show)
        draft = replace(goal) if goal else Goal('', 'daily', '09:00', 'remind', 'notify')
        f = self.frame
        caption(f, 'What should GlidePilot do?', 55)
        text = text_box(f, 82, 78, draft.text, True)
        value = tk.StringVar(value=draft.value)
        entry = tk.Entry(f, textvariable=value, bg=PANEL, fg=LIGHT, insertbackground=MINT,
                         font=font(13), bd=0, highlightthickness=0, exportselection=False)
        hint = caption(f, '', 209)
        info = caption(f, '', 378, 60, WARN)

        def set_trigger(k):
            if draft.trigger != k:
                value.set({'daily':'09:00', 'interval':'60', 'once':time.strftime(
                    '%Y-%m-%d %H:%M',time.localtime(time.time()+3600))}.get(k,''))
            draft.trigger = k
            trigger.effect(text=TRIGGERS[k])
            hint.configure(text=HINTS[k])
            for item in (file_btn, folder_btn, entry):
                item.place_forget()
            if k=='now':
                value.set('')
                hint.configure(text='Once · Return Home for automatic work')
                return
            if k=='change':
                file_btn.place(x=PAD+208, y=235)
                folder_btn.place(x=PAD+275, y=235)
            entry.place(x=PAD,y=235,width=200 if k=='change' else INNER,height=36)

        def path(folder):
            return (filedialog.askdirectory if folder else filedialog.askopenfilename)(parent=self.p.win)

        def monitor(folder):
            result = path(folder)
            if result:
                value.set(result)

        def target(v):
            draft.target = v
            if draft.action=='organize' and draft.trigger=='change':
                value.set(v)
            source.effect(text=v if v else {'brief':'Optional text file · none','digest':'Choose folder…','organize':'Choose folder…',
                                            'shortcut':'Choose Shortcut…'}.get(draft.action,''))

        def pick():
            if draft.action=='shortcut':
                try:
                    options = jobs.shortcuts()
                except Exception:
                    options = []
                if not options:
                    messagebox.showinfo(MENU,'No Shortcuts found. Create one in Apple Shortcuts and check access.',parent=self.p.win)
                    return
                choose(source,{v:v.rsplit('|',1)[0]+' · '+v[-6:] for v in options},target)
            else:
                new = path(draft.action in ('digest','organize'))
                if new:
                    target(new)

        def set_action(k):
            if draft.action != k:
                draft.target = ''
            draft.action = k
            if k in KINDS and draft.mode=='notify':
                set_mode('ask')
            action.effect(text=ACTIONS[k])
            info.configure(text=DISCLOSURE[k])
            source.place_forget()
            clear.place_forget()
            if k in ('shortcut','brief','digest','organize'):
                target(draft.target)
                source.place(x=PAD,y=335)
                if k == 'brief':
                    clear.place(x=PAD+278,y=335)

        def set_mode(k):
            draft.mode = k
            mode.effect(text='Autonomy · '+MODES[k])

        def save():
            draft.text = text.get('1.0','end-1c').strip()
            draft.value = value.get().strip()
            if draft.action in ('digest','organize') and not Path(draft.target or '/nonexistent').is_dir():
                info.configure(text='Choose an existing folder.')
                return
            if draft.action in KINDS and draft.mode=='notify':
                info.configure(text='Choose Ask first or Automatic to run a mission.')
                return
            if draft.mode == 'auto' and not messagebox.askokcancel('Save automatic goal?',
                    draft.text+'\n\n'+TRIGGERS[draft.trigger]+' · '+draft.value+'\n'+ACTIONS[draft.action]+
                    '\n'+draft.target+'\n'+DISCLOSURE[draft.action]+
                    '\n\nRuns without review when full autonomy is on.',parent=self.p.win):
                return
            if self.persist(lambda:self.store.put(draft,time.time(),front_app())):
                if draft.action in KINDS:
                    self.view='missions'
                    self.next_tick=0
                    if self.store.enabled and draft.trigger=='now':
                        self.persist(lambda:self.store.poll(time.time(),front_app()))
                    if not self.error:
                        self.detail(draft.uid)
                        return
                self.show()

        trigger = button(f,'',lambda:choose(trigger,TRIGGERS,set_trigger),170,style='row',tail='down')
        file_btn = button(f,'File',lambda:monitor(False),235,208,61)
        folder_btn = button(f,'Folder',lambda:monitor(True),235,275,75)
        action = button(f,'',lambda:choose(action,ACTIONS,set_action),289,style='row',tail='down')
        source = button(f,'',pick,335,0,272,'row','next')
        clear = button(f,'Clear',lambda:target(''),335,278,72)
        mode = button(f,'',lambda:choose(mode,MODES,set_mode),441,style='row',tail='down')
        button(f,'Save goal',save,495,style='start')
        set_trigger(draft.trigger)
        set_action(draft.action)
        set_mode(draft.mode)
        text.focus_set()

    def voice_request(self,dialog,args,turn,words,current):
        if self.error or self.running or not self.store or not jobs.unlocked():
            return 'Unavailable. Check the Mac lock and goal settings.'
        try:
            return dialog.handle(self.store,args,turn,words,front=front_app(),current=current)
        except OSError:
            if self.store.fault:
                self.fail()
            return 'Could not verify storage or file access. Inspect goals before retrying.'
        except Exception:
            return 'No receipt. Check goals and Shortcut access before retrying.'

    def receive_live(self,bridge,args,turn,heard,valid,future):
        def current():
            return (self.p.source and getattr(self.p.source,'voice_goals',None) is bridge
                    and self.p.stop and self.p.page is self.p.live and not self.p.stop.is_set()
                    and not future.cancelled() and valid())
        if future.done():
            return
        result=(self.voice_request(bridge.dialog,args,turn,heard,current) if current()
                else 'Interrupted. Check existing goals.')
        if not future.done():
            future.set_result(result)

    def stop_voice(self):
        mic,self.listener=self.listener,None
        if mic:
            mic.close()
            self.voice_dialog.pending=None
            self.clear_review()
            self.p.win.after_cancel(self.voice_timer)

    def listen(self):
        if self.error or not self.idle() or self.listener:
            return
        p=self.p
        if p.permission_needed() or p.mic.current()<0:
            messagebox.showinfo(MENU,'Check microphone access and the selected input first.',parent=p.win)
            return
        from speech import Microphone
        from voice_goals import Conversation
        self.alerts.suspend()
        self.clear('Voice goals', self.show)
        self.view='voice'
        self.voice_dialog=Conversation()
        self.voice_turn=0
        self.review_buttons=[]
        self.voice_status=caption(self.frame,'Loading local speech…',62,30,MINT)
        caption(self.frame,'English · On device · No screen sharing or API charges',94,38)
        self.voice_heard=caption(self.frame,'',134,66,LIGHT)
        self.voice_text=text_box(self.frame,202,218,
            'Try saying\n\n“Remind me in ten minutes to stretch”\n“Remind me daily at nine AM to walk”\n'
            '“List goals” then “Pause goal one”\n“Start a mission to open Notes” (paid)\n\n'
            'Review the result. Say “confirm goal” to save or “cancel goal” to discard.')
        caption(self.frame,'Say “stop listening” or press Escape.\nListening stops after two quiet minutes.',423,50)
        button(self.frame,'Stop listening',self.show,484,style='stop')
        mic=self.listener=Microphone(p.inputs[p.mic.current()][0])
        self.voice_deadline=time.monotonic()+120
        self.voice_timer=p.win.after(80,lambda:self.poll_voice(mic))
        mic.start()

    def clear_review(self):
        for b in self.review_buttons:
            b.destroy()
        self.review_buttons=[]
        self.voice_text.place_configure(height=218)

    def voice_result(self,result):
        self.voice_text.configure(state='normal')
        self.voice_text.delete('1.0','end')
        self.voice_text.insert('1.0',result)
        self.voice_text.configure(state='disabled')

    def expire_review(self):
        pending=self.voice_dialog.pending
        if pending and time.monotonic()>=pending[0]:
            self.voice_dialog.pending=None
            self.clear_review()
            self.voice_result('Review expired. Nothing saved. Say the request again.')
            self.voice_status.configure(text='Listening…',fg=MINT)
            return True
        return False

    def review_click(self,mic,pending,words):
        # A delayed click must never approve a replacement proposal.
        if (self.listener is mic and self.voice_dialog.pending is pending
                and not self.expire_review() and self.p.page is self.frame
                and self.frame.winfo_ismapped() and not self.p.stop):
            self.local_turn(mic,words)

    def local_turn(self,mic,words):
        from goal_speech import local_command, simple_reminder
        dialog=self.voice_dialog
        before=dialog.pending
        self.voice_turn+=1
        self.voice_deadline=time.monotonic()+120
        mic.invalidate(.15)
        try:
            args,command=local_command(words,before,self.store)
        except ValueError as exc:
            if before:
                self.voice_status.configure(text='Still pending · Try again or click below',fg=WARN)
            else:
                self.voice_result('No change. '+str(exc))
                self.voice_status.configure(text='Listening…',fg=MINT)
            return
        result=self.voice_request(dialog,args,self.voice_turn,command,
                   lambda:self.listener is mic and not mic.stop.is_set() and not self.p.stop)
        pending=dialog.pending
        if before and pending is before:
            self.voice_status.configure(text='Unavailable · Check goal settings',fg=WARN)
            return
        self.clear_review()
        if pending:
            phrase=pending[1]
            if simple_reminder(pending,self.store):
                result+=' You can also say “save reminder”.'
            self.voice_text.place_configure(height=168)
            self.review_buttons=[
                button(self.frame,phrase.capitalize(),lambda:self.review_click(mic,pending,phrase),
                       380,0,230,'start'),
                button(self.frame,'Cancel',lambda:self.review_click(mic,pending,'cancel goal'),
                       380,238,INNER-238)]
        self.voice_result(result)
        self.voice_status.configure(text='Review · Confirm within 75 seconds' if pending
                                    else 'Listening…',fg=MINT)

    def poll_voice(self,mic):
        if self.listener is not mic:
            return
        if (time.monotonic()>=self.voice_deadline or not self.frame.winfo_ismapped()
                or self.p.page is not self.frame or self.p.stop or not jobs.unlocked()):
            self.show()
            return
        self.expire_review()
        while not mic.events.empty():
            event,words,revision=mic.events.get()
            if event=='error':
                self.stop_voice()
                self.voice_status.configure(text='Microphone off · Check input and try again.',fg=WARN)
                return
            if revision!=mic.revision:
                continue
            if event=='gap':
                self.voice_status.configure(text='Audio interrupted · Repeat the whole phrase',fg=WARN)
            elif event=='partial' and not words:
                self.voice_status.configure(text='Unclear audio · Please repeat',fg=WARN)
            elif event in ('ready','partial'):
                self.voice_status.configure(text='Listening…' if event=='ready' else 'Hearing speech…',fg=MINT)
            elif event=='final' and words:
                if words in ('stop listening','stop','end and mute','go back'):
                    self.show()
                    return
                self.voice_heard.configure(text=words[:120])
                self.local_turn(mic,words)
        self.voice_timer=self.p.win.after(80,lambda:self.poll_voice(mic))
