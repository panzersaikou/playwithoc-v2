"""Recorded transport for the Cluemend trials. No network on replay."""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

from storygraph.clue_schema import digest

ROOT = Path(__file__).resolve().parent
CACHE = ROOT.parent / 'artifacts' / 'cm-real'
MODELS = {'astra': 'gpt-6.3-astra', 'mini': 'gpt-4.1-mini-2025-04-14'}


def save(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, allow_nan=False)+'\n', encoding='utf8')
    tmp.replace(path)


def obj(**props):
    return dict(type='object', properties=props, required=list(props), additionalProperties=False)


def array(item):
    return {'type': 'array', 'items': item}


def utc():
    return datetime.now(timezone.utc).isoformat()


class Client:
    def __init__(self, split, model, method, story, live=False):
        self.root = CACHE / split / model / method / story
        self.model = MODELS[model]
        self.live = live
        self.files = []

    def request(self, name, system, data, schema):
        body = dict(model=self.model, messages=[
            dict(role='system', content=system),
            dict(role='user', content=json.dumps(data, ensure_ascii=False, separators=(',', ':')))],
            response_format=dict(type='json_schema', json_schema=dict(name='result', strict=True, schema=schema)))
        for attempt in range(3):
            f = self.root / f'{name}.{attempt}.json'
            if f.exists():
                record = json.loads(f.read_text(encoding='utf8'))
                if record['hash'] != digest(body):
                    raise ValueError(f'Input mismatch, preserve existing responses: {name}')
            elif self.live:
                if not os.getenv('OPENAI_API_KEY'):
                    raise RuntimeError('Missing OPENAI_API_KEY')
                record = dict(hash=digest(body), requested=self.model, start=utc(), usage={})
                start = time.monotonic()
                try:
                    r = httpx.post('https://api.openai.com/v1/chat/completions',
                                   headers={'Authorization': 'Bearer '+os.environ['OPENAI_API_KEY']},
                                   json=body, timeout=180, follow_redirects=False)
                    record.update(status=r.status_code, request_id=r.headers.get('x-request-id'))
                    record['billing'] = {k: v for k, v in r.headers.items()
                                         if 'cost' in k or 'price' in k or 'charge' in k}
                    if r.is_success:
                        raw = r.json()
                        record.update(returned=raw['model'], usage=raw['usage'], response_id=raw.get('id'),
                                      content=raw['choices'][0]['message'].get('content'),
                                      price_fields={k:v for k,v in raw.items() if 'cost' in k or 'price' in k})
                    else:
                        try:
                            record['error'] = str(r.json()['error']['code'])[:100]
                        except (KeyError, TypeError, ValueError):
                            record['error'] = 'HTTPError'
                except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError) as exc:
                    record['error'] = type(exc).__name__
                record.update(seconds=round(time.monotonic()-start, 4), end=utc())
                save(f, record)
                print(str(f.relative_to(CACHE)), record.get('status'), record.get('error',''),
                      record['usage'].get('total_tokens'), flush=True)
            else:
                raise FileNotFoundError(f)
            self.files.append(f)
            if 'error' not in record:
                if record['returned'] != self.model:
                    raise RuntimeError('Unexpected model '+record['returned'])
                return json.loads(record['content'])
            if record.get('status') not in (None, 408, 429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"request failed {record.get('status')} {record['error']}")
            if self.live:
                time.sleep(4 * 2**attempt)
