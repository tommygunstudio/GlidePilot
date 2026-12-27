"""Local reminder delivery. All state and native controls belong to the Tk thread."""
from collections import deque
from datetime import datetime
import os
import subprocess

import diagnostics


def utterance(text):
    # Treat reminder content as literal speech, including legacy speech commands.
    body = ' '.join(text.replace('[', ' ').replace(']', ' ').replace('\0', ' ').split())
    if len(body) > 200:
        body = body[:200].rsplit(' ', 1)[0] + '. More in GlidePilot.'
    # A brief imperative reads naturally. Longer notes keep their wording.
    if len(body) < 80 and body.split(' ',1)[0].casefold() in {
            'stretch','take','drink','stand','go','check','call','start','finish','meet','leave',
            'walk','water','review','prepare','get','pick','send','look','charge','feed','open'}:
        return "It's time to " + body[:1].lower() + body[1:].rstrip('.') + '.'
    return 'Reminder. ' + body


class MacAudio:
    """One local chime or voice at a time. Never put private text in argv."""
    def __init__(self):
        self.queue = deque()
        self.process = self.key = None
        self.failed = False
        self.kind = None

    def add(self, key, text, settings):
        if key == self.key or any(entry[0] == key for entry in self.queue):
            return
        if settings.chime:
            self.queue.append((key, None))
        if settings.speech:
            self.queue.append((key, utterance(text)))

    def pump(self, active):
        self.queue = deque(entry for entry in self.queue if entry[0] in active)
        if self.process is not None:
            status = self.process.poll()
            if status is None:
                if self.key in active:
                    return
                self.process.terminate()
                try:
                    self.process.wait(timeout=0.3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait()
            elif status != 0:
                self.failed = True
                diagnostics.current('reminder.failed',kind=self.kind)
            else:
                diagnostics.current('reminder.played',kind=self.kind)
            self.process = self.key = None
        if not self.queue:
            return
        key, text = self.queue.popleft()
        self.kind = 'speech' if text else 'chime'
        args = (['/usr/bin/say', '-r', '165', '-f', '-'] if text else
                ['/usr/bin/afplay', '/System/Library/Sounds/Glass.aiff'])
        try:
            self.process = subprocess.Popen(args, stdin=subprocess.PIPE if text else subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env={k:os.environ[k] for k in ('HOME','USER','TMPDIR','LANG') if k in os.environ})
            self.key = key
            if text:
                with self.process.stdin as pipe:
                    pipe.write(text.encode('utf-8'))
        except OSError:
            self.failed = True
            diagnostics.current('reminder.failed',kind=self.kind)

    def stop(self):
        self.queue.clear()
        if self.process is not None:
            try:
                self.pump(set())
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()
                self.process.wait()
                self.process = self.key = None


class Alerts:
    def __init__(self, audio=None, factory=None):
        self.audio = audio or MacAudio()
        self.factory = factory
        self.card = None
        self.selected = None
        self.options = None
        self.last = {}
        self.events = deque()

    def suspend(self):
        self.audio.stop()
        if self.card:
            self.card.hide()
        self.events.clear()

    def sync(self, q, now, allowed):
        options = q.alerts
        if options != self.options:
            self.suspend()
            self.options = options
        if not q.enabled or q.fault:
            self.last.clear()
            self.suspend()
            return
        active = {(g.uid, g.pending):g for g in q.goals.values()
                  if g.action == 'remind' and g.pending and g.state == 'ready'
                  and g.uid not in q.snoozes}
        self.last = {k:v for k,v in self.last.items() if k in active}
        if not active or not allowed:
            self.suspend()
            return
        keys = sorted(active, key=lambda key:key[1])
        ring = False
        for key in keys:
            if key not in self.last or (options.repeat and now >= self.last[key]+60*options.repeat):
                self.audio.add(key, active[key].text, options)
                self.last[key] = now
                ring = True
        self.audio.pump(active)
        if not options.banner:
            if self.card:
                self.card.hide()
            return
        if self.card is None:
            if self.factory is None:
                from reminder_panel import Card
                self.factory = Card
            self.card = self.factory(self.events)
        if self.selected not in active:
            self.selected = keys[0]
        was_hidden = self.card.last is None
        self.card.show(self.selected, active[self.selected].text,
                       datetime.fromtimestamp(self.selected[1]).strftime('%H:%M'),
                       keys, options, ring)
        if (ring or was_hidden) and self.card.last is not None:
            diagnostics.current('reminder.shown')

    def action(self, q, now):
        if not self.events:
            return False
        op, key, keys = self.events.popleft()
        self.events.clear()  # A double click cannot dismiss the next alert.
        if (not q.enabled or not q.alerts.banner or key != self.selected or
                key not in self.last or key[0] in q.snoozes):
            return False
        g = q.goals.get(key[0])
        if not g or g.action != 'remind' or g.state != 'ready' or g.pending != key[1]:
            return False
        if op == 'next':
            self.selected = keys[(keys.index(key)+1)%len(keys)]
            return False
        if op == 'snooze':
            q.snooze(g.uid, now)
            diagnostics.current('reminder.snoozed')
        elif op == 'dismiss':
            q.skip(g.uid, now)
            diagnostics.current('reminder.dismissed')
        else:
            return False
        self.last.pop(key, None)
        return True

    def close(self):
        self.suspend()
        if self.card:
            self.card.close()
            self.card = None
