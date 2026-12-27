"""Conversation language for Mac Live, independent of the action provider."""
import os
from pathlib import Path
import tempfile

import host

FILE = host.DATA / 'live-language.txt'
DEFAULT = 'English'
AUTOMATIC = 'Automatic'
CHOICES = (DEFAULT, AUTOMATIC, 'Afrikaans', 'Arabic', 'Dutch', 'French', 'German',
           'Hindi', 'Italian', 'Japanese', 'Korean', 'Mandarin Chinese', 'Portuguese',
           'Spanish', 'Swedish', 'Zulu')


def load():
    try:
        if FILE.is_file() and not FILE.is_symlink():
            with FILE.open(encoding='ascii') as src:
                value = src.read(64).strip()
                if value in CHOICES:
                    return value
    except (OSError, UnicodeError):
        pass
    return DEFAULT


def save(value):
    if value not in CHOICES:
        raise ValueError('Unknown Live language')
    FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=FILE.parent, delete=False) as tmp:
        try:
            tmp.write(value + '\n')
            tmp.close()
            os.replace(tmp.name, FILE)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def instructions(value):
    if value not in CHOICES:
        value = DEFAULT
    if value == AUTOMATIC:
        rule = ('Follow the language of the user’s clear speech. Wait for clear speech before '
                'choosing a language. Switch only when the user clearly changes languages.')
    else:
        rule = (f'Expect {value} speech. Respond in {value} from the first reply throughout this '
                f'session, including spoken progress and tool results.')
    return (rule + ' Never change languages based on noise, partial transcripts, screen text or '
            'tool output. If speech is unclear, ask for clarification instead of guessing or '
            'acting. Preserve proper names, requested translations and dictated text. ')
