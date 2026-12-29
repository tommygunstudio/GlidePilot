"""Opt-in paid test only. Uses generated speech, synthetic windows and real Live."""
import asyncio
import json
from pathlib import Path
import subprocess
import tempfile
import time
import wave

import action_models
from live_api import Call
from live_desktop import config
from thread_fixture import Thread

QUESTION = ('Review this entire project thread. Scroll down to the bottom. '
            'Tell me the owner, the city, and the color. Do not change anything.')
EXPECTED = ('alice','paris','violet')


def question():
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'question.wav'
        subprocess.run(['/usr/bin/say','-v','Samantha','-o',str(path),'--file-format=WAVE',
                        '--data-format=LEI16@48000',QUESTION],check=True,timeout=20)
        with wave.open(str(path)) as audio:
            assert audio.getparams()[:3]==(1,2,48000)
            return audio.readframes(audio.getnframes())


def options():
    session=config(True,action_models.TERRA)
    session['instructions']+=(' This is an isolated mock thread. Delegate the review to the action worker. '
                              'Wait for verified excerpts. Speak all three findings exactly as read, preserving every name and value.')
    worker=session['delegation']['responses']
    worker['tools']=worker['tools'][:1]
    schema=worker['tools'][0]['parameters']['properties']['actions']
    schema['maxItems']=1
    schema['items']['properties']['kind']['enum']=['observe','goal_check','scroll_run','finish_task','task_blocked','stop_task']
    worker['instructions']+=(' The only app is a simulated full-screen thread. Observe first. '
                             'For a full review, use one scroll_run with app Screen, x 500, y 500, text review, delta -4. '
                             'Its receipt includes visible text. Use finish_task with only the exact requested OCR lines separated by |.')
    return session


async def run(key):
    audio=question()
    test=Thread(fail_at=13)
    s=test.s
    s.last_input=None
    s.input_turn=0
    s.generation=0
    s.spend_alert=False
    s.session=options
    s.picture=lambda: test.screen.copy()
    s.output=lambda frame: None
    at=-65
    def pcm():
        nonlocal at
        at+=1
        return (audio[at*1920:(at+1)*1920] if at>=0 else b'').ljust(1920,b'\0')
    s.pcm=pcm
    s.connected=lambda:None
    # Guard the dispatcher independently of the schema. All nested wheel
    # input goes through the real focus, target and pixel checks on a mock Mac.
    original=s.controls.run
    receipts=[]
    def simulate(args,cancel,deadline):
        if args['kind']=='observe':
            return original(args,cancel,deadline)
        if (args['kind']=='scroll_run' and args['app']=='Screen' and args['text']=='review'
                and args['delta']<0 and not receipts):
            result=original(args,cancel,deadline)
            receipts.append(result)
            return result
        return 'Stopped. Test only permits a read-only review.'
    s.controls.run=simulate
    # No actions outside the simulator, even if a remote response violates its schema.
    backend=s.backend
    def guarded(c,event):
        item=event.get('item') or {}
        if event.get('type')=='response.output_item.done' and item.get('type')=='function_call':
            actions=json.loads(item['arguments'])['actions']
            if actions and actions[0].get('kind')=='finish_task':
                print('Proposed report:',actions[0].get('text'),flush=True)
            if item.get('name')!='mac_control' or len(actions)!=1 or actions[0]['kind'] not in (
                    'observe','scroll_run','goal_check','finish_task','task_blocked','stop_task'):
                c.fail('Outside test scope.')
                return
        backend(c,event)
    s.backend=guarded
    trace=[]
    def record(event,**kw):
        if event in ('review.recheck','review.checkpoint','action.plan','delegation.created','peer.end'):
            row=(event,kw.get('count',kw.get('kind','')))
            trace.append(row)
            print(*row,flush=True)
    s.record=record
    done=None
    last=''
    async def tick(c):
        nonlocal done,last
        if s.finished_turn!=s.input_turn:
            return
        reply=c.transcripts['output']
        if reply!=last or done is None:
            last,done=reply,time.monotonic()
        # Live often acknowledges the request before the worker finishes.
        # Wait for the final answer to settle, with an independent hard cap.
        if time.monotonic()-done>(5 if all(w in reply.lower() for w in EXPECTED) else 18):
            c.stop.set()
    s.tick=tick
    c=Call(s,s.stop,s.report,limit=85)
    c.log=record
    await c.run(key)
    print('Speech:',c.transcripts['input'])
    print('Reply:',c.transcripts['output'])
    print('Pages:',test.index+1,'wheel events:',len(test.posts),'forced interruptions:',test.failures)
    print('Frames:',c.count)
    print('Source findings:',[line for line in receipts[0].splitlines()
                              if line.lower().startswith(('owner ','city ','color '))] if receipts else [])
    print('Verified message numbers:',[i for i in range(1,34) if receipts and
                                       f'message {i} of 33' in receipts[0].casefold()])
    assert test.failures==1 and len(test.posts)==test.index==32
    assert ('review.checkpoint',12) in trace and ('review.recheck',12) in trace
    assert 'Bottom reached' in receipts[0]
    assert 'thread' in c.transcripts['input'].casefold() and c.count['received']>0
    assert all(word in receipts[0].casefold() and word in c.transcripts['output'].casefold()
               for word in EXPECTED)
    assert all(f'message {i} of 33' in receipts[0].casefold() for i in range(1,34))
    test.d.execute.assert_not_called()
    test.d.ax.AXUIElementPerformAction.assert_not_called()
    print('PASS: verified every message and all three spoken findings.')


if __name__=='__main__':
    import os
    if os.environ.get('GP_PAID_REVIEW')!='yes':
        raise SystemExit('Requires explicit GP_PAID_REVIEW=yes and OPENAI_API_KEY.')
    asyncio.run(run(os.environ.pop('OPENAI_API_KEY')))
