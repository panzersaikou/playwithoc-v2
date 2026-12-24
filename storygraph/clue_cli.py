"""Offline Cluemend session using recorded JSON replies or approved evidence.

python -m storygraph.clue_cli run input.json --output report.json
python -m storygraph.clue_cli compare parent.json proposed.json beat-id
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from .clue_adapter import model_extractor
from .clue_schema import digest, require
from .cluemend import Workspace, build, from_v23, scope


def recorded(replies):
    """Replay an explicit transcript only for matching beat text and context.

    Example: {"b2":{"text":"She takes it.","steps":[{"query":...,"answer":...},
              {"record":{"claims":[...]}}]}}. A mismatch cannot silently reuse evidence.
    """
    def call(_, data):
        beat = data['beat']
        row = replies.get(beat['id'], {})
        require(row.get('text') == beat['text'], 'Missing matching extraction')
        steps = row['steps']
        used = data['context']
        require(len(used) < len(steps) and digest(steps[:len(used)]) == digest(used), 'Context mismatch')
        current = steps[len(used)]
        if len(used) == len(steps) - 1:
            return deepcopy(current['record'])
        return dict(lookup=deepcopy(current['query']))
    return model_extractor(call)


def run(job, *, strategy='auto', max_worlds=128):
    model = job['model']
    policy = job.get('policy', 'v1')
    extract = recorded(job.get('replies', {}))
    initial = None
    if 'snapshot' in job:
        parent = job['snapshot']
    elif 'v23' in job:
        parent, initial = from_v23(job['v23'], extract, story_id=job['story_id'],
                                   model=model, policy=policy)
    else:
        parent, initial = build(job['story_id'], job['beats'], extract, model=model,
                                policy=policy, initial=job.get('initial', []),
                                constraints=job.get('constraints', []))
    workspace = Workspace(parent)
    history = []
    for turn in job.get('turns', []):
        require(type(turn.get('accept')) is bool, 'Explicit accept boolean required')
        proposal = workspace.propose(turn['edit'], recorded(turn.get('replies', {})), model=model,
                                     policy=policy, strategy=strategy, max_worlds=max_worlds,
                                     parent_version=turn.get('parent_version'))
        history.append(proposal)
        if not proposal['scope']['complete']:
            break  # Subsequent turns may require a different parent.
        if turn['accept']:
            workspace.accept(proposal['proposal'])
        else:
            workspace.reject(proposal['proposal'])
        proposal['accepted'] = turn['accept']
    return dict(initial=initial, history=history, snapshot=workspace.snapshot)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(required=True, dest='action')
    job = modes.add_parser('run')
    job.add_argument('job', type=Path)
    compare = modes.add_parser('compare')
    compare.add_argument('parent', type=Path)
    compare.add_argument('proposal', type=Path)
    compare.add_argument('target')
    for p in (job, compare):
        p.add_argument('--strategy', choices=['auto', 'enumerate', 'symbolic'], default='auto')
        p.add_argument('--max-worlds', type=int, default=128)
        p.add_argument('--output', type=Path)
    args = parser.parse_args()
    opts = dict(strategy=args.strategy, max_worlds=args.max_worlds)

    def load(path):
        return json.loads(path.read_text(encoding='utf8'))

    try:
        if args.action == 'compare':
            result = scope(load(args.parent), load(args.proposal), args.target, **opts)
        else:
            result = run(load(args.job), **opts)
        data = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output:
            with args.output.open('x', encoding='utf8') as stream:
                print(data, file=stream)
        else:
            print(data)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
