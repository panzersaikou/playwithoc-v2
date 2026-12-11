"""Copy an existing sagas directory for v2 testing, refusing to overwrite any target."""
import argparse
from pathlib import Path
import shutil


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source', help='Original backend_new/sagas directory')
    p.add_argument('--target', default=str(Path(__file__).resolve().parents[1] / 'backend_new/sagas'))
    a = p.parse_args()
    source, target = Path(a.source).expanduser().resolve(), Path(a.target).expanduser().resolve()
    if not source.is_dir() or not list(source.glob('*/episodes/*/init/director.json')):
        p.error('Source is not a sagas directory containing episodes')
    if target.exists():
        p.error('Target already exists. Choose an unused --target directory; nothing was overwritten.')
    if target.is_relative_to(source):
        p.error('Target must not be inside the source workspace')
    shutil.copytree(source, target, ignore=shutil.ignore_patterns('.graph-backups'))
    print(f'Copied existing stories to {target}. Original directory is unchanged.')
    print('If using a custom target, set STORY_WORKSPACE_ROOT to that absolute path in .env.')


if __name__ == '__main__':
    main()
