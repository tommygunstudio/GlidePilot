"""An optional second listen for names in a public software question.

Only the WebRTC audio track supplies bytes. The result can refine a public
query but cannot alter the Live command, authorize input or start a search.
"""
import asyncio
from collections import deque
import io
import re
import wave

import host

OPT_IN = host.DATA / 'public-search-speech-check.txt'
MAX_SECONDS = 12
VERSION = re.compile(r'(?<![\w.])v?(\d{1,3}(?:\.\d{1,3}){1,3})(?!\w|\.\d)', re.I)
SOFTWARE = re.compile(r'\b(?:version|software|programming|release(?:d)?|updates?)\b', re.I)
# These are vocabulary hints, never an alias table. Only consider a new name
# when the independent transcription heard it in the same sentence.
TERMS = ('Python','Java','JavaScript','Rust','Go','Ruby','PHP','Swift','Kotlin',
         'Ubuntu','Linux','macOS','iOS','Windows','Android','Chrome','Firefox',
         'Safari','Blender','Docker','Xcode','OpenAI','Claude','Codex','ChatGPT',
         'GlidePilot','TypeScript','React','Django','PostgreSQL','Debian','Fedora')
NAMES = {term.casefold(): term for term in TERMS}


class Clip:
    """Bounded, memory-only PCM. Invalidate the entire clip across mute."""
    def __init__(self):
        self.frames = deque(maxlen=MAX_SECONDS*50)
        self.epoch = None

    def feed(self, now, pcm, epoch, muted):
        if muted or epoch != self.epoch:
            self.frames.clear()
            self.epoch = epoch
        if not muted and len(pcm) == 1920:
            self.frames.append((now, pcm))

    def take(self, start, end, epoch):
        frames = self.frames
        self.frames = deque(maxlen=MAX_SECONDS*50)
        if not frames or epoch != self.epoch or start is None or end-start > MAX_SECONDS:
            return None
        # Captions trail the audio. Include the onset, never future speech.
        frames = [p for t,p in frames if start-1.6 <= t <= end+.12]
        if len(frames) < 18:
            return None
        data = io.BytesIO()
        with wave.open(data, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(48000)
            wav.writeframes(b''.join(frames))
        return data.getvalue(), len(frames)*20


async def transcribe(clip, key, english):
    import httpx2
    data = dict(model='gpt-transcribe',
                prompt='A public question about software releases. Preserve exact product names and dotted version numbers.',
                **{'keywords[]':list(TERMS)})
    if english:
        data['languages[]'] = 'en'
    async with httpx2.AsyncClient(timeout=4,trust_env=False,follow_redirects=False) as api:
        async with asyncio.timeout(5):
            response = await api.post('https://api.openai.com/v1/audio/transcriptions',
                                      headers={'Authorization':'Bearer '+key}, data=data,
                                      files={'file':('speech.wav',clip,'audio/wav')})
            response.raise_for_status()
            return response.json()['text']


def refined(query, transcript):
    """Change at most one name. Require agreement on the question and digits."""
    if not isinstance(transcript,str) or len(transcript)>300:
        return query
    def tokens(s):
        return list(re.finditer(r"[\w']+",s))
    a,b = tokens(query),tokens(transcript)
    # Live sometimes leaves the final zero off a version. Keep the user's
    # original number rather than borrowing digits from a second transcript.
    def words(tokens):
        return [x.group().casefold() for x in tokens]
    left,right=words(a),words(b)
    if VERSION.search(query) and VERSION.search(transcript):
        if left[-1:] == ['0'] and len(left)==len(right)+1:
            left.pop()
        elif right[-1:] == ['0'] and len(right)==len(left)+1:
            right.pop()
    if len(left)!=len(right) or len(left)<4:
        return query
    changes=[i for i,(x,y) in enumerate(zip(left,right)) if x!=y]
    if len(changes)!=1:
        return query
    i=changes[0]
    name=NAMES.get(right[i])
    if not name or left[i] in NAMES or not left[i].isalpha() or i==0:
        return query
    if not (i+1<len(left) and left[i+1].isdigit() or
            left[i-1] in ('of','for','is','did','was','the','when') or
            i+1<len(left) and left[i+1] in ('version','release','released')):
        return query
    return query[:a[i].start()]+name+query[a[i].end():]
