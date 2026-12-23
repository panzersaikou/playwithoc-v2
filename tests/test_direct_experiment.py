from collections import Counter
import unittest

from experiments.direct import LEVELS, cases, score


class DirectExperimentTests(unittest.TestCase):
    def test_cases_and_scoring(self):
        rows = list(cases())
        self.assertEqual(Counter(gold for _, gold, _ in rows), dict.fromkeys(LEVELS, 15))
        self.assertTrue(all(set(data) == {'prior', 'target'} for _, _, data in rows))
        for i in range(0, 45, 3):
            self.assertEqual(len({r[2]['target'] for r in rows[i:i+3]}), 1)
        labels = {key: gold for key, gold, _ in rows}
        self.assertEqual(len(labels), 45)
        self.assertEqual(score(labels)['macro_f1'], 1)
        labels['01-1'] = 'PASS'
        self.assertEqual(score(labels)['matrix'][1], [1, 14, 0])
        labels.pop('01-1')
        with self.assertRaises(ValueError):
            score(labels)
