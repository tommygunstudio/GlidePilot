"""Classify speech boundaries. Live captions can inhibit but never authorize input."""
import re, unicodedata


def plain(value):
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',value).casefold().replace("’","'").replace("'","")))

PAUSE = .6
# Each of these is also an ordinary word, as in "why there is no sound".
REDIRECT = re.compile(r"\W*(no|actually|instead|i meant|scratch that|wrong one|not that|"
                      r"don['’]?t|do not|never|change of plan)\b\s*(,)?", re.I)
# Unambiguous even without punctuation, and even if split across fragments.
MIDWAY = re.compile(r'\b(?:no,? (?:the|not)|actually,? (?:no|not|the other|cancel|stop)|scratch that|'
                    r'(?<!what )i meant the)\b', re.I)
# A sentence cannot end here, so the next word belongs to it.
DANGLING = frozenset(
    'i we they he she there who which what why when where how is are was were am be been being has have had '
    'do does did can could will would shall should may might must with without to or and but if of for in on '
    'at as than so the a an my your our their his her its called named says say said saying'.split())


def correction(delta, before='', pause=0.0, speaker_changed=False):
    """The redirecting words, or an empty string.

    A redirect may revoke a worker, never authorize its replacement. Captions
    arrive in fragments, so a word counts only where a new phrase can start.
    """
    match = REDIRECT.match(delta)
    if match:
        prior = before.rstrip()
        if (not prior or speaker_changed or prior[-1] in '.,;:!?…—–' or match[2]
                or re.search(r'[.,;:!?…—–]', delta[:match.start(1)])
                or (not delta[0].isspace() and match[1][0].isupper())):
            return delta
        if (plain(prior).split() or [''])[-1] not in DANGLING and (
                pause >= PAUSE or plain(match[1]) in ('dont', 'do not')):
            return delta
    tail = before[-80:]
    for match in MIDWAY.finditer(tail+delta):
        if match.end() > len(tail):
            return (tail+delta)[match.start():]
    return ''


def complaint(value):
    """Context cue only. An objection is never permission to operate."""
    t=plain(value)
    return bool(re.search(
        r"\b(?:thats (?:wrong|not (?:right|it|what i meant))|i (?:dont|do not) like (?:that|this)|"
        r"(?:you|it) (?:still )?(?:didnt|did not|havent|hasnt|missed|forgot)|"
        r"(?:still|same) (?:a |the )?(?:typo|wrong|misspelt|misspelled|unchanged|incorrect)|"
        r"(?:typo|mistake|error) (?:is )?still|nothing changed|that didnt work|"
        r"(?:you made|you left|theres|there is) (?:a |another )?(?:typo|spelling error)|"
        r"you (?:misspelled|misspelt|missed (?:one|another|it))|it still says|"
        r"(?:fix|correct) (?:that|it|the typo)|why didnt you)\b", t))


MIC = r'mute(?: (?:the |my |your )?(?:mic|microphone|yourself))?'
DISCONNECT = re.compile(
    r'(?:(?:yes|yeah|yep|alright|right|great|thanks|thank you|im done|thats all|ok|okay|please|now|'
    r'glidepilot|glide pilot|can you|could you|would you|just|you can|you may|go ahead and) )*'
    r'(?:(?:(?:stop|end) (?:sharing(?: (?:my |the )?screen)?|screen sharing)|'
    r'(?:stop|end|finish) (?:the |this )?(?:live )?session)(?: and '+MIC+r')?|'
    r'stop listening|and mute|(?:end and )?'+MIC+r')'
    r'(?: now| please| thanks| thank you)*')


def end_sharing(value):
    return bool(DISCONNECT.fullmatch(plain(value.replace('&',' and '))))


class VoiceEnd:
    """One local privacy control. Never interpret a suffix of a longer request."""
    QUIET = 1.25

    def __init__(self):
        self.words = ''
        self.due = None

    def hear(self, delta, now, last, speaker_changed):
        # A delegation or a model interjection must not strip "don't" or
        # "type" from an unfinished sentence. Keep a bounded, whole burst.
        gap = now-last if last is not None else float('inf')
        if gap >= 2.55:
            self.words = ''
        elif self.words is not None and self.due is None and (gap >= self.QUIET or speaker_changed):
            if not re.search(r'\b(?:dont|not|never|type|write|say|repeat|called|to|how do i|end|stop|and)$',
                             plain(self.words)):
                self.words = ''
        self.due = None
        if self.words is None or len(self.words)+len(delta)>512:
            self.words = None
            return
        self.words += delta
        if end_sharing(self.words):
            self.due = now+self.QUIET


def boundary(value):
    t=plain(value)
    if not t:return ''
    if re.fullmatch(r'(?:please )?(?:delete|send|change|move|do) (?:nothing|none of (?:it|them))(?: please)?',t):return 'stop'
    if end_sharing(value):
        return 'mute'
    if re.match(r'^(?:(?:ok|okay|please|now|hey|actually|just|can you|could you|would you) )*(?:stop|pause|cancel|hold on|hold up|hang on|wait|never mind|nevermind|forget it|leave it|dont continue|do not continue|thats enough|no more)\b',t):
        return 'stop'
    if re.search(r'\b(?:no wait|please stop|stop now|cancel that|thats enough|stop there|lets stop|you can stop|you may stop|that will do|thatll do)$',t):
        return 'stop'
    ack=r'(?:thank you(?: very much)?|thanks(?: a lot)?|great|good|excellent|perfect|awesome|brilliant|cool|nice(?: work)?|lovely|fine|amazing|fantastic|all right|alright|well done|good job|okay|ok|done|enough|all done|all good|thats (?:it|all|fine|great|good|perfect|plenty|right|done|better|enough|good enough)|that is (?:it|all|fine|good|great|perfect|enough)|that works|that worked|looks good|that looks good|i like (?:that|this)(?: one)?|i love (?:it|that)|good job at finding that quickly|were done|we are done|im done|no thanks|for now|for me|so much|very good|got it|cheers|glidepilot)'
    if re.fullmatch(r'(?:thanks|thank you|thats (?:all|it|enough)|great|perfect)(?: (?:for that|that will be all|you can stop|were good|im good|we are good|im happy|im happy with that))',t):
        return 'ack'
    if t in ('no','yes','yeah','yep','sure','alright') or re.fullmatch(r'(?:(?:yes|yeah|yep|sure|alright|very) )?'+ack+r'(?: '+ack+r')*',t):
        return 'ack'
    if re.fullmatch(r'(?:no )?(?:i (?:dont|do not) like (?:that|this)|thats wrong|thats not (?:right|it|what i meant))',t):return 'stop'
    if re.match(r'^(?:(?:so|ok|okay|and|well|now|hey) )*(?:is (?:it|this|that|the task|everything) (?:done|complete|finished|working)|are (?:you|we) (?:done|finished|still|working)|how (?:far|many|much|is it|did)|did (?:it|you|that)|whats (?:happening|the status|going on)|what (?:are you|happened|did you|is the status)|have you|has (?:it|that)|any progress|status|why (?:are|is|did))\b',t):
        return 'status'
    return ''
