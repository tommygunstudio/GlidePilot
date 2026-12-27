"""Local Mac goal queue. Single writer, persist-before-dispatch, no catch-up loops."""
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timedelta
from missions import Work, Outcome, KINDS, AI, fingerprint
import fcntl
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
from uuid import uuid4

TRIGGERS = {'now':'Start now', 'once': 'Once', 'daily': 'Daily', 'interval': 'Every N minutes',
            'change': 'File or folder changes', 'front': 'App comes to front'}
ACTIONS = {'mission':'Desktop mission · Terra', 'organize':'Sort copies by type',
           'remind': 'Reminder', 'digest': 'Local folder report', 'shortcut': 'Run Apple Shortcut',
           'brief': 'AI brief · Terra', 'desktop': 'AI desktop · Terra'}
MODES = {'notify': 'Notify only', 'ask': 'Ask first', 'auto': 'Automatic'}
CAPS = (0, 1, 3, 6, 12, 24)
DAY = 86400
MAX_GOALS = 32
MINUTES = (1, 2, 5, 10, 15, 30, 60)


@dataclass(frozen=True)
class AlertSettings:
    speech: bool = True
    chime: bool = True
    banner: bool = True
    repeat: int = 5
    snooze: int = 5

    def __post_init__(self):
        if (any(type(v) is not bool for v in (self.speech, self.chime, self.banner))
                or type(self.repeat) is not int or self.repeat not in (0, *MINUTES)
                or type(self.snooze) is not int or self.snooze not in MINUTES):
            raise ValueError('Invalid reminder settings.')



def stamp(path):
    try:
        s = os.stat(path, follow_symlinks=False)
        return f'{s.st_dev}:{s.st_ino}:{s.st_mtime_ns}:{s.st_size}'
    except FileNotFoundError:
        return 'missing'


def schedule(kind, value, now):
    """Use local calendar time for daily tasks, elapsed time for intervals."""
    try:
        if kind == 'now' and not value:
            return now
        if kind == 'once':
            dt = datetime.strptime(value, '%Y-%m-%d %H:%M')
            if dt.timestamp() <= now or datetime.fromtimestamp(dt.timestamp()) != dt:
                raise ValueError
            return dt.timestamp()
        if kind == 'daily':
            at = datetime.strptime(value, '%H:%M').time()
            dt = datetime.combine(datetime.fromtimestamp(now).date(), at)
            if dt.timestamp() <= now:
                dt += timedelta(days=1)
            return dt.timestamp()
        if kind == 'interval' and value.isdecimal() and 15 <= int(value) <= 10080:
            return now + int(value)*60
        if kind == 'change' and Path(value).is_absolute() and '\x00' not in value:
            return 0
        if kind == 'front' and value.strip():
            return 0
    except (OverflowError, ValueError, OSError):
        pass
    raise ValueError({'once':'Use a future local date and time, YYYY-MM-DD HH:MM.',
                      'daily':'Use local time, HH:MM.', 'interval':'Enter 15 to 10080 minutes.',
                      'front':'Enter an app name, such as Safari.'}.get(kind, 'Choose a file or folder.'))


@dataclass
class Goal:
    text: str
    trigger: str
    value: str
    action: str
    mode: str
    target: str = ''
    uid: str = field(default_factory=lambda: uuid4().hex)
    due: float = 0
    watermark: str = ''
    pending: float = 0
    last: float = 0
    state: str = 'ready'
    history: list = field(default_factory=list)
    work: Work = field(default_factory=Work)

    @property
    def single(self):
        return self.trigger in ('now','once')

    def snapshot(self):
        if self.action=='organize' and self.target==self.value:
            return fingerprint(self.target)
        return stamp(self.value)

    def row(self):
        row=asdict(self)
        if self.work==Work():
            row.pop('work')
        return row

    def validate(self):
        if (self.action not in ACTIONS or self.mode not in MODES or self.trigger not in TRIGGERS
                or self.state not in ('ready','paused','running','done','blocked')
                or not self.text.strip() or len(self.text)>800 or len(self.value)>2048
                or not re.fullmatch('[a-f0-9]{32}', self.uid)):
            raise ValueError('Enter a goal of 1–800 characters and select its options.')
        if self.action not in KINDS and self.work!=Work():
            raise ValueError('Unexpected mission progress.')
        if self.action in KINDS and self.mode=='notify':
            raise ValueError('Select Ask first or Automatic for missions.')
        if self.action == 'shortcut':
            name, _, uid = self.target.rpartition('|')
            if not name or not re.fullmatch(r'(?i)[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', uid):
                raise ValueError('Choose a Shortcut from the list.')
        elif self.action in ('digest','organize') or (self.action == 'brief' and self.target):
            if not Path(self.target).is_absolute():
                raise ValueError('Choose an input path.')
        elif self.target:
            raise ValueError('Unexpected input for this action.')

    def arm(self, now, front, *, resume=False):
        if not resume:
            self.work=Work()
        self.validate()
        self.due = (0 if self.work.follow and self.single else schedule(self.trigger, self.value, now))
        if self.trigger == 'change':
            self.watermark = self.snapshot()
        if self.trigger == 'front':
            self.watermark = str(front.casefold() == self.value.casefold())
        self.pending = 0
        self.state = 'ready'

    def poll(self, now, front):
        if self.state != 'ready':
            return False
        if self.work.follow:
            if now<self.work.follow or self.pending:
                return False
            self.pending=self.work.follow
            return True
        if self.trigger in ('change', 'front'):
            current = (self.snapshot() if self.trigger == 'change'
                       else str(front.casefold() == self.value.casefold()))
            if current == self.watermark:
                return False
            self.watermark = current
            if (self.trigger == 'change' or current == 'True') and not self.pending:
                self.pending = now
            return True
        if not self.due or now < self.due:
            return False
        self.pending = self.pending or self.due
        self.due = 0 if self.single else schedule(self.trigger, self.value, now)
        return True

    def available(self, now):
        # Coalesce event bursts. Stale automated work needs explicit review.
        return (self.state == 'ready' and self.pending and self.mode == 'auto'
                and 0 <= now-self.pending <= 900 and
                (self.trigger not in ('front','change') or now-self.last >= 900))

    def dismiss(self,now):
        self.work=Work(last_result=self.work.last_result)
        self.result(now,'done' if self.single else 'ready','Dismissed without running.')

    def result(self, now, state, text):
        if self.work.follow:
            self.work=replace(self.work,follow=0,note='')
        self.history = [[int(now), state, text[:4096]], *self.history[:4]]
        self.state = state
        self.pending = 0


class Queue:
    def __init__(self, path):
        self.path = Path(path)
        self.goals = {}
        self.enabled = False
        self.cap = 3
        self.charges = []
        self.alerts = AlertSettings()
        self.snoozes = {}
        self.lock = None
        self.revision = 0
        self.fault = False
        self.next_scan = {}
        if self.path.exists() or self.path.is_symlink():
            self.acquire()
            try:
                if self.path.is_symlink() or self.path.stat().st_size > 4_000_000:
                    raise ValueError
                data = json.loads(self.path.read_text(encoding='utf8'))
                if data['version'] != 1 or data['cap'] not in CAPS or type(data['enabled']) != bool:
                    raise ValueError
                self.enabled, self.cap, self.charges = data['enabled'], data['cap'], data['charges']
                if not isinstance(self.charges, list) or not all(type(v) in (int,float) for v in self.charges):
                    raise ValueError
                self.alerts = AlertSettings(**data.get('alerts', {}))
                for uid, until in data.get('snoozes', {}).items():
                    if type(until) not in (int, float) or not math.isfinite(until) or until <= 0:
                        raise ValueError('Invalid snooze.')
                    self.snoozes[uid] = until
                for row in data['goals']:
                    g = Goal(work=Work(**row.pop("work",{})),**row)
                    g.validate()
                    if g.uid in self.goals or len(self.goals)>=MAX_GOALS:
                        raise ValueError
                    self.goals[g.uid] = g
                    if g.state == 'running':
                        g.result(time.time(), 'blocked', 'Interrupted. Check the outcome before resuming.')
            except Exception:
                self.close()
                raise

    def acquire(self):
        if self.lock is not None:
            return
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(self.path.with_suffix('.lock'), os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except Exception:
            os.close(fd)
            raise
        self.lock = fd

    def close(self):
        if self.lock is not None:
            os.close(self.lock)
            self.lock = None

    def save(self):
        if self.fault:
            raise OSError('Storage unavailable')
        try:
            if self.lock is None:
                self.acquire()
                if self.path.exists() or self.path.is_symlink():
                    raise OSError('Reload the queue')
            # Keep v1 goal rows readable by older releases. Re-arming or dismissing
            # an occurrence clears its snooze without shifting a recurring schedule.
            self.snoozes = {uid: until for uid, until in self.snoozes.items()
                            if uid in self.goals and self.goals[uid].pending
                            and self.goals[uid].state == 'ready' and self.goals[uid].action == 'remind'}
            data = dict(version=1, enabled=self.enabled, cap=self.cap, charges=self.charges,
                        alerts=asdict(self.alerts), snoozes=self.snoozes,
                        goals=[g.row() for g in self.goals.values()])
            with tempfile.NamedTemporaryFile(mode='w', dir=self.path.parent, encoding='utf8', delete=False) as f:
                try:
                    json.dump(data, f, ensure_ascii=False, allow_nan=False)
                    f.flush()
                    os.fsync(f.fileno())
                    f.close()
                    os.replace(f.name, self.path)
                finally:
                    Path(f.name).unlink(missing_ok=True)
            self.revision += 1
        except Exception:
            self.enabled = False
            self.fault = True
            raise

    def put(self, goal, now, front='', *, resume=False):
        old = self.goals.get(goal.uid)
        if old and old.state == 'running':
            raise ValueError('Stop this task before editing.')
        if not old and len(self.goals) >= MAX_GOALS:
            raise ValueError('Remove a goal first. Limit 32.')
        g = replace(goal)
        g.arm(now, front, resume=resume)
        self.goals[g.uid] = g
        self.next_scan.pop(g.uid,None)
        self.save()

    def snooze(self, uid, now):
        g = self.goals.get(uid)
        if not (self.enabled and g and g.state == 'ready' and g.pending and g.action == 'remind'):
            raise ValueError('This reminder is no longer due.')
        self.snoozes[uid] = now + self.alerts.snooze * 60
        self.save()

    def poll(self, now, front=''):
        if not self.enabled:
            return
        changed = False
        for uid, until in list(self.snoozes.items()):
            if now >= until:
                del self.snoozes[uid]
                changed = True
        for g in self.goals.values():
            try:
                if g.action=='organize' and g.trigger=='change' and g.target==g.value:
                    # Limit metadata scans. No contents read until a run is authorized.
                    if self.next_scan.get(g.uid,0)>now:
                        continue
                    self.next_scan[g.uid]=now+30
                changed |= g.poll(now, front)
            except (OSError, ValueError):
                g.result(now, 'blocked', 'Cannot check this trigger. Check access and resume.')
                changed = True
        if changed:
            self.save()

    def used(self, now):
        return sum(t > now-DAY for t in self.charges)

    def claim(self, uid, now, *, manual=False):
        g = self.goals[uid]
        if (not self.enabled or uid in self.snoozes or g.mode == 'notify' or g.state != 'ready' or not g.pending or
                any(v.state == 'running' for v in self.goals.values()) or
                (not manual and not g.available(now))):
            raise ValueError('This goal is not ready to run.')
        g.validate()
        if g.action in AI:
            if self.used(now) >= self.cap:
                raise ValueError('AI limit reached. Review when budget is available.')
            self.charges = [t for t in self.charges if t > now-DAY] + [now]
        if g.action in KINDS:
            if g.work.complete:
                g.work=Work(last_result=g.work.last_result)
            elif g.work.follow:
                g.work=replace(g.work,follow=0)
        g.state, g.last, g.pending = 'running', now, 0
        self.save()
        return replace(g)

    def checkpoint(self, uid, work):
        g=self.goals[uid]
        if g.state!='running' or g.action not in KINDS or not isinstance(work,Work):
            raise ValueError('Mission is no longer active.')
        g.work=work
        self.save()

    def finish(self, uid, now, success, message):
        g = self.goals[uid]
        if g.state != 'running':
            return
        if success and g.action in KINDS:
            if not isinstance(message,Outcome) or not (message.work.complete or message.work.follow):
                success,message=False,'Missing mission verification. Inspect the result.'
            else:
                # One occurrence owns its follow-ups. Coalesce missed recurring
                # slots instead of running a second copy immediately afterwards.
                if not g.single and g.due and g.due<=now:
                    g.due=schedule(g.trigger,g.value,now)
                waiting=bool(message.work.follow)
                g.result(now,'ready' if waiting or not g.single else 'done',message.report)
                g.work=message.work
                self.save()
                return
        g.result(now, ('done' if g.single else 'ready') if success else 'blocked', message)
        self.save()

    def skip(self, uid, now):
        g = self.goals[uid]
        if g.pending and g.state == 'ready':
            g.dismiss(now)
            self.save()
