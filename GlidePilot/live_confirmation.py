"""One spoken decision across verified Mac confirmation screens.

A receipt can advance an existing dialog, never start or repeat an operation.
Use local Accessibility evidence only. Keep identities out of disk logs.
"""
from dataclasses import dataclass
from collections.abc import Sequence
import re
import time
from urllib.parse import urlsplit

from window_index import attribute


@dataclass(frozen=True)
class Stage:
    identity: tuple
    address: str
    subject: str
    action: str
    level: int
    surface: object

    def question(self):
        if self.level == 2:
            return f'{self.action} {self.subject}?'
        return f'{self.action} {self.subject}, including its confirmation steps?'


@dataclass(frozen=True)
class Receipt:
    stage: Stage
    turn: int
    deadline: float

    def matches(self, stage, turn):
        return (stage is not None and self.turn == turn and time.monotonic() < self.deadline
                and self.stage.identity == stage.identity and self.stage.address == stage.address
                and self.stage.action == stage.action
                and self.stage.subject == stage.subject and self.stage.level < stage.level
                and self.stage.surface != stage.surface)


def document_id(ax, win):
    # Safari sometimes exposes the document only on its web area.
    from safari_window import ax_url, WindowChanged
    try:
        urls = set(ax_url(win, lambda el, key: attribute(ax, el, key)))
    except WindowChanged:
        return ''
    return urls.pop() if len(urls) == 1 else ''


def azure_group(address):
    """The group itself. Never strip a child resource suffix or trust a tab title."""
    try:
        url = urlsplit(address)
    except ValueError:
        return None
    if url.scheme != 'https' or url.netloc.lower() != 'portal.azure.com':
        return None
    match = re.fullmatch(
        r'(?:@[^/?#]+/)?resource/subscriptions/[a-z0-9-]+/resourceGroups/'
        r'([a-z0-9_().-]{1,90})(?:/overview)?/?', url.fragment, re.I)
    return match[1] if match else None


def dialog(ax, element, window):
    # Only inspect ancestors of the actual button. Another open tab, background
    # sheet or neighbouring row cannot establish the current target.
    for _ in range(18):
        element = attribute(ax, element, 'AXParent')
        if not element or element == window:
            return None
        if (attribute(ax, element, 'AXRole') == 'AXSheet' or
                attribute(ax, element, 'AXSubrole') in ('AXDialog','AXSystemDialog') or
                attribute(ax, element, 'AXModal')):
            return element
    return None


def scope_is_clear(ax, sheet, subject, *, require_name=False):
    """Fail closed on optional extra scope, another field or incomplete traversal."""
    todo = [sheet]
    matched = False
    for _ in range(80):
        if not todo:
            return matched or not require_name
        node = todo.pop()
        role = attribute(ax, node, 'AXRole')
        if role in ('AXCheckBox','AXRadioButton','AXPopUpButton','AXComboBox','AXSwitch','AXTextArea'):
            return False
        if role == 'AXTextField':
            if not subject.startswith('resource group ') or attribute(ax,node,'AXValue') != subject.removeprefix('resource group '):
                return False
            matched = True
        children = attribute(ax, node, 'AXChildren')
        if children:
            if not isinstance(children, Sequence) or len(children) > 80:
                return False
            todo.extend(children)
    return False


def stage(ax, anchor, win, el, effect, name):
    """Recognize a named request, then a different, matching confirmation surface."""
    if effect not in ('delete','commit') or not win or not name:
        return None
    if attribute(ax, el, 'AXWindow') != win:
        return None
    address = document_id(ax, win)
    if not address:
        return None
    identity = (*anchor[:3], win, effect)
    group = azure_group(address) if effect == 'delete' else None
    sheet = dialog(ax, el, win)
    if sheet is None:
        # Never infer group scope from a generic Delete in a list or VM page.
        if group and name.casefold() == 'delete resource group':
            return Stage(identity, address, 'resource group '+group, 'Delete', 0, win)
        return None
    title = attribute(ax, sheet, 'AXTitle') or attribute(ax, sheet, 'AXDescription')
    if not isinstance(title, str):
        return None
    title = ' '.join(title.split()).rstrip('?')
    # Some dialogs name the group only in the challenge field. Match both
    # the typed value and the resource-group URL. A title alone is insufficient.
    if (group and title.casefold() in ('delete resource group','delete a resource group')
            and name.casefold() == 'delete'):
        subject = 'resource group '+group
        if scope_is_clear(ax, sheet, subject, require_name=True):
            return Stage(identity, address, subject, 'Delete', 1, sheet)
        return None
    # Require the action AND exact subject in the dialog. A bare "Are you sure?"
    # or a change such as "delete all dependencies" must start a new review.
    match = re.fullmatch(r'(?:(Confirm) )?(Delete|Shut down|Restart) (.{1,140})', title, re.I)
    if not match:
        return None
    confirm, action, subject = match.groups()
    action = action.capitalize()
    if (action == 'Delete') != (effect == 'delete'):
        return None
    if group:
        if subject != 'resource group '+group:
            return None
    elif subject.casefold().startswith('resource group '):
        return None
    if name.casefold() not in (action.casefold(), 'confirm', 'yes', 'continue'):
        return None
    if not scope_is_clear(ax, sheet, subject):
        return None
    return Stage(identity, address, subject, action, 2 if confirm else 1, sheet)


def prepare(source, args):
    """Run under the Live action lock. Only a single button may spend a receipt."""
    source.next_confirmation = None
    receipt, source.confirmation = source.confirmation, None
    source.checking_confirmation = None
    if not receipt:
        return
    kind = args['kind']
    if kind in ('click', 'activate_control'):
        source.checking_confirmation = receipt
        return
    # Azure's group-name challenge can require a focus click and plain typing.
    # No shortcut, submit, other field edit, or navigation may inherit permission.
    from goal_context import leaves
    steps = list(leaves(args))
    group = azure_group(receipt.stage.address)
    if (group and receipt.stage.level == 0 and steps and
            [s['kind'] for s in steps] in (['type'], ['click','type']) and
            steps[-1].get('text') == group):
        source.next_confirmation = receipt


def delivered(source, result, current):
    """A proposed continuation is valid only after a successful, current dispatch."""
    receipt, source.next_confirmation = source.next_confirmation, None
    source.confirmation = None
    if (receipt and receipt.turn == source.input_turn and current()
            and result.startswith(('Delivered ', 'Verified '))
            and time.monotonic() < receipt.deadline):
        source.confirmation = receipt
