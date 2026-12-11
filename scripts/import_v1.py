"""Import existing accepted prose and selected branch ancestry into the graph lab."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from storygraph.legacy import convert


def main():
    p = argparse.ArgumentParser()
    p.add_argument('episode_dir')
    p.add_argument('--branch', default='main')
    p.add_argument('--output', required=True)
    a = p.parse_args()
    story = convert(a.episode_dir, a.branch)
    output = Path(a.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(story, ensure_ascii=False, indent=2) + chr(10), encoding='utf-8')
    print('Imported', len(story['events']), 'events. Graph status:', story['provenance']['annotation_status'])


if __name__ == '__main__':
    main()
