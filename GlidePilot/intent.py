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
    r'(?:(?:yes|yeah|yep|alright|right|great|cool|perfect|so|hey|thanks|thank you|im done|thats all|ok|okay|please|now|'
    r'glidepilot|glide pilot|computer|can you|could you|would you|just|you can|you may|go ahead and) )*'
    r'(?:(?:(?:stop|end) (?:sharing(?: (?:my |the )?screen)?|screen sharing)|'
    r'(?:stop|end|finish) (?:the |this )?(?:live )?session)(?: and '+MIC+r')?|'
    r'stop listening|and mute|(?:end and )?'+MIC+r')'
    r'(?: now| please| thanks| thank you| glidepilot| glide pilot| computer)*')


def end_sharing(value):
    return bool(DISCONNECT.fullmatch(plain(value.replace('&',' and '))))


class VoiceEnd:
    """One local privacy control. Never interpret a suffix of a longer request."""
    QUIET = 1.25

    def __init__(self):
        self.words = ''
        self.long = False
        self.due = None

    def hear(self, delta, now, last, speaker_changed):
        # A delegation or a model interjection must not strip "don't" or
        # "type" from an unfinished sentence. Keep a bounded, whole burst.
        gap = now-last if last is not None else float('inf')
        if gap >= 2.55:
            self.words = ''
            self.long = False
        elif self.due is None and (gap >= self.QUIET or speaker_changed):
            if not re.search(r'\b(?:dont|not|never|type|write|say|repeat|called|to|how do i|end|stop|and)$',
                             plain(self.words)):
                self.words = ''
                self.long = False
        self.due = None
        # An oversized burst cannot match, but keep its tail so that the next
        # pause can start a new one and a trailing "don't" is still seen.
        self.long |= len(self.words)+len(delta)>512
        self.words = (self.words+delta)[-512:]
        self.arm(now)

    def arm(self, now, request=None):
        # A delegation can arrive while the transcript is still settling.
        # Never match just the worker's suffix or prolong an existing timer.
        if request and not self.words and not self.long and end_sharing(request):
            self.words = request
        if self.due is None and not self.long and end_sharing(self.words):
            self.due = now+self.QUIET
        return self.due is not None


SETTING_REPLY = re.compile(
    r'(?:(?:no|ok|okay|please|actually|just|can you|could you) )*'
    r'(?:leave|keep) (?:it|that) (?:off|on|disabled|enabled|unchecked|private|unsent)'
    r'(?: for now| please| thanks| thank you)*$')


def boundary(value):
    t=plain(value)
    if not t:return ''
    # “Leave it” alone cancels. “Leave it off” resolves a setting choice.
    if SETTING_REPLY.fullmatch(t):return 'choice'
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


ATTENTION = (
    ' You are GlidePilot, also called Computer. No wake word is needed. Expect natural requests, '
    'follow-ups and answers (“Circle Search”, “Clear it”). Use the task, dialogue, timing and voice '
    'to tell who is being addressed. Side conversations, calls, background audio, reading '
    'aloud and quotations are not instructions. If users turn to someone else, or you are unsure whether '
    'they are addressing you, stay silent. Do not acknowledge, delegate, search, change the goal, treat '
    'it as approval or describe what you heard. Resume only on a clearly directed request. Ignore the '
    'intervening conversation. Respect stop and end sharing immediately.')


class Attention:
    """Inhibit obvious asides before routing captions. Never authorize an action.

    The Live model has the acoustic and conversational context. This backstop
    also rejects mistaken delegations and suppresses spoken interruptions.
    No voice prints or cross-session speaker profiles.
    """
    ADDRESS = re.compile(r'^(?:(?:hey|ok|okay|hi|hello|thanks|right|now|sorry) )*'
                         r'(?:glide ?pilot|computer)\b')
    VOCATIVE = re.compile(r'^(?:(?:hey|hi|hello|thanks|okay|ok|sorry) )?([^\W\d_]+) '
                          r'(?:(?:can|could|would|will|did|are|do|have) you|please|'
                          r'go ahead|pass|grab|bring|open|send|click|delete|search|look up|listen|'
                          r'circle|highlight|annotate|point to|clear|show|select|draw)\b')
    # A control's label can itself be a verb ("Circle Search", "Click Send").
    # The first verb is part of the request, not the name of a bystander.
    COMMANDS = frozenset(('circle highlight annotate draw point show clear dismiss remove hide explain '
                          'click press tap double right select open close find search choose read scroll '
                          'copy paste type write edit change move drag undo redo check look start resume '
                          'continue cancel pause mute end keep leave repeat try switch toggle enable disable '
                          'use make tell give take compare describe summarize summarise get bring grab reply respond answer draft send add launch').split())
    COMMON = frozenset(('please can could would will should do did how what where why when were'
                        ' yes no now you i just then also and or okay ok right yeah actually so'
                        ' instead first next wait stop dont never not lets hey hi hello sorry thanks'
                        ' quickly kindly again finally help go there glide computer the to on is').split()) | COMMANDS
    GREETING = re.compile(r'^(?:hi|hello|hey) (\w+)\b')
    SIDE = re.compile(
        r'\b(?:i (?:was|am) (?:just )?(?:talking|speaking) to (?:someone|somebody|him|her|them|my|the)|'
        r'i (?:wasnt|am not) (?:talking|speaking) to you|not talking to you|that wasnt for you|'
        r'you werent supposed to hear|im (?:talking|speaking) to (?!you\b|glide ?pilot\b|the computer\b)|'
        r'i told (?:him|her|them) to)\b|'
        r'^(?:(?:hey|hi|hello|okay|thanks|sorry) )?(?:honey|sweetheart|darling|babe|love|mum|mom|dad|kids|guys|team|everybody|siri|alexa)\b|'
        r'^(?:(?:hi|hey|hello|ok|okay) )?(?:(?:can|could|will|would) you (?:please )?)?(?:pass (?:me |the )|'
        r'(?:get|grab|bring) (?:that\b|(?:me|us) (?:the |a |some )?(?:salt|water|coffee|food|drink|keys))|'
        r'come (?:here|over)|pick (?:me|us) up|'
        r'(?:close|shut|open) the (?:door|fridge)|what (?:do|would) you (?:want|like) for |'
        r'are you (?:coming|hungry|ready to leave)|ill (?:be right back|call you|see you)|'
        r'who are you talking to|did you (?:eat|feed|pick up)|how was your day)\b')
    REPORTED = re.compile(r'\b(?:he|she|they) (?:just )?(?:said|says|asked|told me)\b')
    # Reported speech inside a request is content, not a side conversation.
    REQUEST = re.compile(r'^(?:(?:hey|ok|okay|please|now|and|then|can you|could you|would you|will you) )*'
                         r'(?:'+'|'.join(sorted(COMMANDS))+r'|what|when|where|how|why|which|go)\b')
    RETURN = re.compile(r'^(?:(?:ok|okay|please|now|actually|can you|could you|would you) )*'
                        r'(?:scroll (?:up|down)|why (?:are you not|arent you) (?:answering|listening|responding)|'
                        r'(?:check|look|open|show|go to) (?:in )?(?:the )?(?:system settings|settings|preferences)|'
                        r'(?:clear|remove) (?:the |my )?(?:circle|arrow|annotations?|overlay)|'
                        r'(?:open|launch|switch to) (?!it\b|that\b|this\b|the\b|my\b|your\b)\w{3,}|'
                        r'search (?:the web|online)|(?:point to|circle|highlight|annotate|draw an arrow to) '
                        r'(?:the |my |this |that )?(?:button|screen|icon|search|menu|field|window)|'
                        r'(?:what|whats|what is) (?:is )?on (?:my |the )?screen|'
                        r'(?:resume|continue) (?:the |my )?(?:task|walkthrough|review))\b')

    def __init__(self):
        self.quiet=False
        self.at=None
        self.burst=''
        self.direct=False

    def hear(self,delta,now,reply):
        fresh=self.at is None or now-self.at>=1.25 or reply
        self.at=now
        if self.quiet and (end_sharing(delta) or plain(delta) in ('stop','stop now','please stop')
                           or self.ADDRESS.match(plain(delta))):
            fresh = True
        if fresh:
            self.burst=''
            self.direct=False
        self.burst=(self.burst+delta)[:512]
        words=plain(self.burst)
        name=self.VOCATIVE.match(words)
        safety=end_sharing(self.burst) or words in ('stop','please stop','cancel','pause','stop now')
        addressed=bool(self.ADDRESS.match(words))
        greeting=self.GREETING.match(words)
        # Streaming captions can end inside "Hey, ci|rcle". A prefix is
        # inconclusive until we see the rest of the word or the next one.
        other=(greeting and greeting[1] not in self.COMMON and
               (greeting.end()<len(words) or
                not any(word.startswith(greeting[1]) for word in self.COMMON)))
        # An arbitrary word before a command is not a person's name.
        # Require direct address punctuation or a greeting. Streaming
        # transcripts often contain contractions like "okay, it's open".
        named = (name and name[1] not in self.COMMON and
                 re.search(r'(?<![\w’\x27])'+re.escape(name[1])+r'\s*[,!:]', self.burst, re.I))
        aside=(self.SIDE.search(words) or named or other or
               self.REPORTED.search(words) and not self.REQUEST.match(words))
        if not safety and re.search(r'\b(?:not talking to you|wasnt (?:for|talking to) you|talking to someone else)\b',words):
            self.quiet=True
            return None
        if not self.direct and not safety and not addressed and aside:
            self.quiet=True
        if self.quiet:
            if not (safety or addressed or (not aside and self.RETURN.match(words))):
                return None
            # Release only this new request. Suppressed words never prefix it.
            self.quiet=False
            self.direct=addressed
            return self.burst
        self.direct |= addressed
        return delta
