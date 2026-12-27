"""Small on-device English command set. Only completed local phrases reach here."""
import re
import time

from voice_goals import request

UNITS = ('zero one two three four five six seven eight nine ten eleven twelve thirteen '
         'fourteen fifteen sixteen seventeen eighteen nineteen').split()
NUMBERS = {word:i for i,word in enumerate(UNITS)}
NUMBERS.update(twenty=20,thirty=30,forty=40,fifty=50,sixty=60,ninety=90,a=1,an=1)


def number(word):
    word=word.replace('-',' ')
    if word.isdecimal() and len(word)<=5:
        return int(word)
    if word in NUMBERS:
        return NUMBERS[word]
    parts=word.split()
    if (len(parts)==2 and parts[0] in NUMBERS and NUMBERS[parts[0]]>=20
            and NUMBERS[parts[0]]%10==0 and parts[1] in UNITS[1:10]):
        return NUMBERS[parts[0]]+NUMBERS[parts[1]]
    raise ValueError('Use a number such as fifteen or thirty.')


def timing(words,now):
    words=words.replace('a.m.', 'am').replace('p.m.', 'pm')
    if words in ('every minute','every hour','every day'):
        words=words.replace('every ','every one ')
    if words.endswith(' from now'):
        words='in '+words.removesuffix(' from now')
    m=re.fullmatch(r'(in|every) (.+?) (minute|hour|day)s?',words)
    if m:
        n=number(m[2])*{'minute':1,'hour':60,'day':1440}[m[3]]
        return dict(trigger='in' if m[1]=='in' else 'interval',value=str(n))
    m=re.fullmatch(r'(daily|every day|today|tomorrow) at (.+?) *(a\.? ?m|p\.? ?m)',words)
    if m:
        parts=m[2].replace(':',' ').split(maxsplit=1)
        h=number(parts[0])
        minute=number(parts[1]) if len(parts)>1 else 0
        if not 1<=h<=12 or not 0<=minute<60:
            raise ValueError('Use a valid time.')
        at=f'{h%12+(12 if m[3].startswith("p") else 0):02}:{minute:02}'
        if m[1] in ('daily','every day'):
            return dict(trigger='daily',value=at)
        from datetime import date,timedelta
        day=date.fromtimestamp(now)+timedelta(days=int(m[1]=='tomorrow'))
        return dict(trigger='once',value=f'{day} {at}')
    m=re.fullmatch(r'when (?:i open |i switch to )([\w .+-]{1,55})',words)
    if m:
        return dict(trigger='front',value=m[1])
    raise ValueError('Try “in ten minutes”, “daily at nine AM” or “when I open Safari”.')


def parse(phrase, now=None):
    words=' '.join(phrase.casefold().strip(' .!?,').replace(',',' ').split())
    now=time.time() if now is None else now
    if words in ('confirm goal','confirm automatic goal'):
        return request('confirm')
    if words in ('cancel','cancel goal','never mind','never mind that'):
        return request('cancel')
    m=re.fullmatch(r'(?:list|show|read) (?:my )?(?:goals|reminders|schedules)(?: page (.+))?',words)
    if m:
        return request('list',goal=str(number(m[1])) if m[1] else '')
    m=re.fullmatch(r'(show|pause|resume|delete|dismiss|reschedule|rename|change|move) (?:goal|reminder|schedule) (?:number )?(.+)',words)
    if m:
        op,ref=m.groups()
        changes={}
        if op in ('reschedule','change','move','rename'):
            # Local speech sometimes renders “one to in” as “1-2 in”.
            if op!='rename':
                ref=re.sub(r'^(\d+)-2 (?=in |daily |every |today |tomorrow |when )',r'\1 to ',ref)
            ref,sep,new=ref.partition(' to ')
            if not sep and op!='rename':
                ref,sep,new=ref.partition(' for ')
            if not sep or not new:
                raise ValueError('Try “reschedule goal one to daily at eight AM”.')
            changes=dict(text=new) if op=='rename' else timing(new,now)
            op='edit'
        try:ref=str(number(ref))
        except ValueError:pass
        return request(op,goal=ref,**changes)
    m=re.fullmatch(r'(?:please )?(?:remind me|create a reminder|set a reminder|schedule a reminder) (.+?) to (.+)',words)
    if m:
        when=m[1]
        # A short unstressed “in” can disappear during transcription.
        if re.fullmatch(r'[\w -]+ (?:minute|hour|day)s?',when) and not when.startswith(('in ','every ','when ')):
            when='in '+when
        return request('create',text=m[2],**timing(when,now))
    m=re.fullmatch(r'(?:please )?remind me to (.+?) ((?:in|every|daily|today|tomorrow|when) .+)',words)
    if m:
        return request('create',text=m[1],**timing(m[2],now))
    m=re.fullmatch(r'(?:start|create|schedule) (?:an? )?(automatic )?mission(?: (.+?))? to (.+)',words)
    if m:
        when=timing(m[2],now) if m[2] and m[2]!='now' else dict(trigger='now',value='')
        return request('create',text=m[3],action='mission',mode='auto' if m[1] else 'ask',**when)
    m=re.fullmatch(r'(?:create|schedule) (?:an? )?(brief|desktop task) (.+?) to (.+)',words)
    if m:
        return request('create',text=m[3],action='desktop' if m[1]=='desktop task' else 'brief',
                       mode='ask',**timing(m[2],now))
    raise ValueError('Try “remind me in ten minutes to stretch” or “list goals”.')


def simple_reminder(pending, queue):
    """Alternate confirmations must never reactivate other schedules."""
    if not pending:
        return False
    _, phrase, op, goal, _, watching = pending
    return (op == 'create' and phrase == 'confirm goal' and goal.action == 'remind'
            and goal.mode == 'notify' and (watching or not queue.goals))


def local_command(words, pending, queue):
    """Constrain the local recognizer's final transcript to the current turn."""
    words = ' '.join(words.casefold().strip(' .!?,').split())
    if not pending:
        return parse(words), words

    # Only whole phrases. Never infer consent from a substring, a bare yes,
    # a fuzzy match or the transcript of an unrelated command.
    phrase = pending[1]
    if words in ('cancel', 'cancel goal', 'cancel go', 'cancel gold', 'cancel reminder',
                 'never mind', 'never mind that', 'nevermind', 'do not confirm goal',
                 "don't confirm goal", 'do not confirm', "don't confirm"):
        return request('cancel'), words
    if words == phrase or (simple_reminder(pending, queue) and words in
            ('confirm go', 'confirmed goal', 'confirm gold', 'save reminder')):
        return request('confirm'), phrase
    raise ValueError('Still pending. Repeat the confirmation or use the buttons.')
