"""Mac Live consent at the point of effect. A caption or tool cannot press Allow."""
import asyncio
import time

END_TOOL = dict(type='function',name='end_live',strict=True,
    description='End GlidePilot screen sharing and mute for a clear current user request only. '
                'Never for another app, dictation, a quotation, or an ambiguous request. No spoken success.',
    parameters=dict(type='object',properties={},required=[],additionalProperties=False))


def request(source,kind,detail,current):
    from window_recording import Review
    if not current() or not getattr(source,'live_reviews',False):
        return False
    review=Review(kind,detail)
    until=time.monotonic()+30
    source.report('local_review',review)
    try:
        while not review.done.wait(.05):
            if not current() or time.monotonic()>=until:
                return False
        return review.accepted and current() and time.monotonic()<until
    finally:
        review.answer(False)
        source.report('review_closed',review)


async def approve(source,kind,detail,current):
    return await asyncio.to_thread(request,source,kind,detail,current)


def target(source,step):
    """Resolve actual labels and app. Unknown input targets require a decision."""
    from action_sequence import target as locate
    from accessible_controls import label
    from goal_context import RISK
    from mac_actions import key_name
    from window_index import attribute
    kind=step['kind']
    if kind=='file_trash':
        try:
            item=source.controls.files.resolve(step['source'],ref_only=True)
            return 'Move to Trash',str(item.path)
        except Exception:
            return 'Move to Trash','Unidentified target'
    if kind=='chat_send':
        return 'Send message',step['app']
    if kind=='activate_control':
        return 'Activate control',step['text']
    if kind=='key':
        chord=key_name(step['text'])
        # Some apps (notably Mail) send without Return.
        if (chord.split('+')[-1] not in ('enter','numpadenter','delete','backspace','forwarddelete','space')
                and set(chord.split('+')) not in ({'cmd','shift','d'},{'ctrl','d'},{'cmd','shift','s'})):
            return
    elif kind not in ('click','double_click','right_click','middle_click'):
        return
    d=source.driver
    try:
        pid,app=d.foreground()
        wid,_=d.front_window(pid)
        ax=d.ax
        if kind=='key':
            element=attribute(ax,ax.AXUIElementCreateApplication(pid),'AXFocusedUIElement')
        else:
            hit,pos=locate(source,source.view,step)
            err,element=ax.AXUIElementCopyElementAtPosition(ax.AXUIElementCreateSystemWide(),*pos,None)
            if err or hit[0]!=pid or hit[1][0]!=wid:
                raise ValueError
        if ax.AXUIElementGetPid(element,None)!=(0,pid):
            raise ValueError
        role=attribute(ax,element,'AXRole')
        sub=attribute(ax,element,'AXSubrole')
        name=label(ax,element)
        window=next(w for w in d.windows() if w.get('kCGWindowNumber')==wid and w.get('kCGWindowOwnerPID')==pid)
        title=window.get('kCGWindowName') or ''
        if not RISK.search(' '.join([app,title,name])) and not source.controls.chat.bound:
            if kind=='key':
                if chord=='enter' and 'AXSearchField' in (role,sub):
                    return
                if chord=='space' and role in ('AXTextArea','AXTextField','AXSearchField'):
                    return
            elif role in ('AXSearchField','AXTextField','AXTextArea','AXTab','AXRadioButton','AXScrollBar'):
                return
            elif name and role in ('AXDisclosureTriangle','AXMenuButton','AXPopUpButton'):
                return
        what=chord if kind=='key' else kind.replace('_',' ')
        return what,app,str(wid),str(role),name or 'Unidentified control'
    except Exception:
        return (chord if kind=='key' else kind,'Unidentified target')


def permit(source,step,current):
    """Called for each native step, including keys inside grouped operations."""
    if not getattr(source,'live_reviews',False):
        return True
    effect=target(source,step)
    if effect is None:
        return True
    from visual_loop import focus
    anchor=focus(source.driver)
    if not anchor or not anchor[1] or not current():
        return False
    from goal_context import Goal
    from visual_loop import snapshot
    def current_stamp():
        try:
            return Goal.stamp(snapshot(source,dict(kind='observe'),source.generation,show_cursor=False))
        except Exception:
            return None
    seen=current_stamp()
    if not seen or seen[0]!=anchor:
        return False
    detail=' · '.join(' '.join(v.split()) for v in effect)
    if len(detail)>300 or not request(source,'live_action',detail,current):
        return False
    # A changing or unidentified target cannot inherit an earlier decision.
    return (current() and focus(source.driver)==anchor and current_stamp()==seen and current()
            and effect==target(source,step)
            and 'Unidentified target' not in effect)
