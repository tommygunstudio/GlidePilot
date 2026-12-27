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


def boundary(value):
    t=plain(value)
    if not t:return ''
    if re.fullmatch(r'(?:please )?(?:delete|send|change|move|do) (?:nothing|none of (?:it|them))(?: please)?',t):return 'stop'
    if re.fullmatch(r'(?:(?:ok|okay|please|now|can you|could you|would you|just) )*(?:stop sharing|end sharing|(?:stop|end|finish) (?:the |this )?(?:live )?session|stop listening|mute(?: (?:the |my |your )?(?:mic|microphone|yourself))?|end and mute)(?: now| please| thanks)*',t):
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
