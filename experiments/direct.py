"""Offline scoring or explicit live, text-only evaluation on 45 synthetic cases."""
import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

LEVELS = ('PASS', 'REVIEW', 'CONFLICT')
PROMPT = """Judge the target passage against the preceding passage for narrative consistency.
PASS means consistent or a reasonable omission of ordinary details.
REVIEW means material uncertainty or a missing important explanation.
CONFLICT requires positive incompatible evidence. Missing evidence alone is insufficient.
Respect narrative time and distinguish beliefs and speech from reality.
Return one verdict and a brief reason in Chinese."""
FORMAT = {'type': 'json_schema', 'json_schema': {
    'name': 'direct_verdict', 'strict': True, 'schema': {
        'type': 'object', 'additionalProperties': False, 'required': ['verdict', 'reason'],
        'properties': {'verdict': {'type': 'string', 'enum': list(LEVELS)},
                       'reason': {'type': 'string'}}}}}


def cases():
    lines = Path(__file__).with_name('injection.txt').read_text(encoding='utf8').splitlines()
    for group, line in enumerate(lines, 1):
        dimension, _, _, _, target, *variants = line.split('|')
        for index, (label, prior) in enumerate(zip(LEVELS, variants, strict=True)):
            yield f'{group:02}-{index}', label, dict(prior=prior, target=target)


def score(predictions):
    labels = {key: gold for key, gold, _ in cases()}
    if predictions.keys() != labels.keys():
        raise ValueError('Expected one prediction per case')
    matrix = [[0] * 3 for _ in LEVELS]
    for key, gold in labels.items():
        matrix[LEVELS.index(gold)][LEVELS.index(predictions[key])] += 1
    f1 = [2 * row[i] / (sum(row) + sum(r[i] for r in matrix))
          for i, row in enumerate(matrix)]
    return dict(matrix=matrix, correct=sum(row[i] for i, row in enumerate(matrix)),
                total=len(labels), macro_f1=sum(f1) / len(f1))


def evaluate(model, path):
    with path.open('x', encoding='utf8') as out:
        for key, _, data in cases():
            body = dict(model=model, response_format=FORMAT, messages=[
                dict(role='system', content=PROMPT),
                dict(role='user', content=json.dumps(data, ensure_ascii=False))])
            request = Request('https://api.openai.com/v1/chat/completions',
                              data=json.dumps(body).encode(),
                              headers={'Authorization': 'Bearer ' + os.environ['OPENAI_API_KEY'],
                                       'Content-Type': 'application/json'})
            with urlopen(request, timeout=180) as response:
                result = json.load(response)
            row = dict(id=key, requested=model, returned=result['model'], usage=result['usage'],
                       reply=json.loads(result['choices'][0]['message']['content']))
            print(json.dumps(row, ensure_ascii=False), file=out, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file', type=Path)
    parser.add_argument('--live', metavar='MODEL', help='Send 45 paid requests to a new file')
    args = parser.parse_args()
    if args.live:
        evaluate(args.live, args.file)
    rows = [json.loads(line) for line in args.file.read_text(encoding='utf8').splitlines()]
    predictions = {r['id']: r['reply']['verdict'] for r in rows}
    if len(predictions) != len(rows):
        parser.error('Duplicate case IDs')
    print(json.dumps(score(predictions), indent=2))
