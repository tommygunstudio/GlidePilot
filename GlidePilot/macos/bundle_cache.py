"""Keep external Python imports from writing bytecode into a signed Mac app."""
import argparse
import os
from pathlib import Path
import stat


def module_dirs(resources):
    def fail(error):
        raise error

    for root in (resources / 'pilot', resources / 'runtime'):
        if root.is_symlink():
            raise ValueError(f'Unexpected linked resource directory: {root}')
        for folder, dirs, files in os.walk(root, onerror=fail, followlinks=False):
            if '__pycache__' in dirs or any(f.endswith(('.pyc', '.pyo')) for f in files):
                raise ValueError(f'Python cache in bundle: {folder}. Use a clean source.')
            if any(f.endswith('.py') for f in files):
                yield Path(folder)


def configure(resources, *, prepare_copy=False):
    # The app and MCP use -B, but another interpreter can import these files.
    # CPython skips cache creation if the parent directory is read-only.
    for folder in list(module_dirs(resources)):
        mode = stat.S_IMODE(folder.stat().st_mode)
        desired = mode | stat.S_IWUSR if prepare_copy else mode & ~0o222
        if mode != desired:
            folder.chmod(desired)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('resources', type=Path)
    parser.add_argument('--prepare-copy', action='store_true',
                        help='Allow updates in a fresh staging copy before rebuilding.')
    options = parser.parse_args()
    configure(options.resources, prepare_copy=options.prepare_copy)
