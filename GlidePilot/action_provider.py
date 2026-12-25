"""Mac-only Live provider. Never store a credential with the model choices."""
import json
import os
import tempfile
from pathlib import Path

import host

HAIKU = 'claude-haiku-5-5'
SONNET = 'claude-sonnet-5-6'
OPUS = 'claude-opus-5-6'
MODELS = {HAIKU: 'Haiku 5.5', SONNET: 'Sonnet 5.6', OPUS: 'Opus 5.6'}
FILE = host.DATA / 'live-provider.json'


def load():
    if host.WINDOWS:
        return False, SONNET
    try:
        if FILE.is_symlink():
            raise ValueError
        with FILE.open(encoding='ascii') as f:
            row = json.loads(f.read(512))
        if type(row['claude']) is bool and row['model'] in MODELS:
            return row['claude'], row['model']
    except FileNotFoundError:
        return False, SONNET
    except (OSError, ValueError, KeyError, TypeError):
        pass
    # An unreadable choice must not silently start billing a different provider.
    raise ValueError('Choose an action provider again in Settings.')


def save(claude, model):
    if host.WINDOWS or type(claude) is not bool or model not in MODELS:
        raise ValueError('Unknown Live provider or model')
    FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=FILE.parent, delete=False) as f:
        try:
            json.dump(dict(claude=claude, model=model), f)
            f.close()
            os.replace(f.name, FILE)
        finally:
            Path(f.name).unlink(missing_ok=True)


def valid(key):
    return key.startswith('sk-ant-') and 20 <= len(key) <= 1024 and all(33 <= ord(c) <= 126 for c in key)
