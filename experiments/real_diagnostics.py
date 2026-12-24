"""Post-hoc checks on the held-out predictions only. No new model requests."""
from collections import Counter
import json

from .cluemend_score import LABELS
from .real_direct import cases
from .real_model import ROOT, save
from .real_score import ARMS
from .cluemend_dev import gold_rows

BASE = ROOT / 'cluemend-live' / 'heldout'


def compute(rows):
    gold = {(s, int(t), int(b)): y for s,t,b,y,*_ in gold_rows(cases('heldout'))}
    pred = {arm:{} for arm in ARMS}
    recovery = {}
    for row in rows:
        arm = row['model'] + '_' + row['method']
        sid, t = row['story'], row['turn']
        if row.get('structural_recovery'):
            recovery.setdefault(sid, t)
        for k, v in row['labels'].items():
            pred[arm][sid, t, int(k)] = v
    assert all(set(p) == set(gold) for p in pred.values())

    def stats(arm, eligible, censored=False):
        keys = [k for k in gold if eligible(k)]
        pairs = Counter((gold[k], 'INCOMPLETE' if censored and k[1] >= recovery.get(k[0], 7)
                         else pred[arm][k]) for k in keys)
        score = sum(2*pairs[label, label] / sum(n*((a==label)+(b==label))
                    for (a,b), n in pairs.items()) for label in LABELS)/3
        return dict(n=len(keys), macro_f1=score,
                    completed=sum(n for (a,b),n in pairs.items() if b!='INCOMPLETE'))

    def paired(model):
        before, after = pred[model+'_direct'], pred[model+'_graph']
        changes = Counter((before[k],after[k]) for k in gold if gold[k]=='REPAIR')
        return [[changes[a,b] for b in LABELS] for a in LABELS]

    return dict(first_recovery_turn=recovery,
                unaffected_stories={a:stats(a, lambda k:k[0] not in recovery) for a in ARMS},
                mini_graph_if_abstain_from_first_recovery=stats('mini_graph',lambda k:True,True),
                required_transition_order=LABELS,
                required_from_direct_to_graph={m:paired(m) for m in ('mini','astra')})


if __name__ == '__main__':
    result = compute(json.loads((BASE/'predictions.json').read_text(encoding='utf8')))
    save(BASE/'sensitivity.json', result)
    print(result)
