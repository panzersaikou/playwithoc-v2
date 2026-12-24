"""Offline accounting. Publish only replay fields; private billing identifiers stay in artifacts."""
from collections import Counter
import json
from math import ceil

from .real_model import CACHE, ROOT, save

LIVE = ROOT / 'cluemend-live'
PUBLIC = ('hash', 'requested', 'returned', 'status', 'usage', 'content', 'seconds', 'error')


def entry(split, model, method, story, file, raw):
    name, attempt, _ = file.split('.')
    usage = raw['usage']
    prompt, completion = usage.get('prompt_tokens', 0), usage.get('completion_tokens', 0)
    cached = usage.get('prompt_tokens_details', {}).get('cached_tokens', 0)
    total = usage.get('total_tokens', 0)
    if not 0 <= cached <= prompt or total != prompt + completion:
        raise ValueError('Invalid usage ' + file)
    turn = 0 if name.startswith('build') else int(name[1])
    return dict(split=split, model=model, method=method, story=story,
                     turn=turn, call=file, status=raw.get('status'), reported=bool(usage),
                     retry=int('-fix' in name or int(attempt)>0 or
                               (split == 'dev' and name=='build2')),
                     prompt=prompt, cached=cached, output=completion, total=total,
                     seconds=raw['seconds'], start=raw.get('start'), end=raw.get('end'),
                     request_id=raw.get('request_id'), response_id=raw.get('response_id'),
                     returned=raw.get('returned'))


def ledger(split):
    rows, responses = [], []
    for path in sorted((CACHE / split).glob('*/*/*/*.json')):
        model, method, story, file = path.relative_to(CACHE / split).parts
        raw = json.loads(path.read_text(encoding='utf8'))
        responses.append(dict(path=path.relative_to(CACHE / split).as_posix(),
                              **{key: raw[key] for key in PUBLIC if key in raw}))
        rows.append(entry(split, model, method, story, file, raw))
    return rows, responses


def counts(rows):
    out = dict(calls=len(rows), unreported=sum(not r['reported'] for r in rows),
               **{f:sum(r[f] for r in rows) for f in ('prompt','cached','output','total','retry')})
    out['uncached'] = out['prompt'] - out['cached']
    out['billed_usd'] = None
    return out


def report(rows):
    arms = {}
    for arm in sorted({r['model']+'_'+r['method'] for r in rows}):
        subset = [r for r in rows if r['model']+'_'+r['method'] == arm]
        durations = Counter()
        for r in subset:
            if r['turn']:
                durations[r['story'],r['turn']] += r['seconds']
        values = sorted(durations.values())
        arms[arm] = dict(**counts(subset), stages={
            'initial': counts([r for r in subset if not r['turn']]),
            'edits': counts([r for r in subset if r['turn']]),
            'retry_subset': counts([r for r in subset if r['retry']])},
            cumulative=[counts([r for r in subset if r['turn'] <= i])['total'] for i in range(7)],
            turn_request_seconds={str(p):round(values[ceil(len(values)*p/100)-1], 3) for p in (50,95)})
    return dict(total=counts(rows), arms=arms)


def export():
    all_rows = []
    for split in ('dev', 'heldout'):
        rows, responses = ledger(split)
        if not rows:
            raise ValueError('Missing split')
        all_rows.extend(rows)
        save(LIVE / split / 'usage.json', report(rows))
        with (LIVE / split / 'replay.jsonl').open('w',encoding='utf8') as f:
            for entry in responses:
                f.write(json.dumps(entry, ensure_ascii=False, separators=(',', ':'))+'\n')
    for key in ('response_id','request_id'):
        ids = [r[key] for r in all_rows if r[key]]
        if len(ids) != len(set(ids)):
            raise ValueError(f'Duplicate {key}')
    save(CACHE.parent / 'cluemend-ledger.json', sorted(all_rows,key=lambda r:r['start']))
    print(counts(all_rows))


if __name__ == '__main__':
    export()
