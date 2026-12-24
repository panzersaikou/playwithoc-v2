"""Recompute results from the public bundle, with no key, httpx, or private ledger."""
import json
import unittest

from experiments.real_collect import replay
from experiments.real_diagnostics import compute
from experiments.real_model import archive, MODELS
from experiments.real_score import score
from experiments.real_usage import LIVE, PUBLIC, entry, report


class PublicReplay(unittest.TestCase):
    def test_predictions_metrics_and_usage(self):
        for split, trials, calls, total in [('dev', 48, 73, 73140), ('heldout', 288, 408, 484217)]:
            with self.subTest(split=split):
                def published(file):
                    return json.loads((LIVE / split / file).read_text(encoding='utf8'))

                records = archive(split)
                self.assertEqual(len(records), calls)
                ledger = []
                for path, record in records.items():
                    self.assertTrue(set(record) <= {'path', *PUBLIC})
                    model, method, story, file = path.split('/')
                    self.assertEqual(record['status'], 200)
                    self.assertEqual(record['returned'], MODELS[model])
                    self.assertEqual(record['requested'], MODELS[model])
                    ledger.append(entry(split, model, method, story, file, record))
                costs = report(ledger)
                self.assertEqual(costs, published('usage.json'))
                self.assertEqual(costs['total']['total'], total)
                self.assertEqual(costs['total']['unreported'], 0)

                rows = replay(split)
                self.assertEqual(len(rows), trials)
                self.assertEqual(rows, published('predictions.json'))
                self.assertEqual(json.loads(json.dumps(score(split, rows))), published('scores.json'))
                if split == 'heldout':
                    self.assertEqual(json.loads(json.dumps(compute(rows))), published('sensitivity.json'))
