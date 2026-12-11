"""Evaluate hand-authored impact fixtures. This does NOT measure LLM story quality."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from storygraph.engine import analyze, baseline_scope
from storygraph.fixtures import scenarios


def metrics(predicted, expected):
    tp=len(predicted & expected);fp=len(predicted-expected);fn=len(expected-predicted)
    return {"tp":tp,"fp":fp,"fn":fn,
            "precision":tp/(tp+fp) if tp+fp else None,
            "recall":tp/(tp+fn) if tp+fn else None}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',default='docs/fixture_results.json');args=parser.parse_args()
    rows=[]
    for c in scenarios():
        out=analyze(c['story'],c['target_id'],c['patch'])
        baseline={r['event_id'] for r in baseline_scope(c['story'],c['target_id']) if r['decision']=='candidate'}
        mandatory={r['event_id'] for r in out['impacts'] if r['mandatory']}
        review={r['event_id'] for r in out['impacts'] if r['decision'] in ('review','rewrite')}
        expected=set(c['expected_rewrite'])
        rows.append({'case':c['id'],'expected_rewrite':sorted(expected),'v1_gate_candidates':sorted(baseline),
                     'v2_mandatory':sorted(mandatory),'v2_review_and_mandatory':sorted(review),
                     'v1_gate_vs_required':metrics(baseline,expected),'v2_mandatory_vs_required':metrics(mandatory,expected),
                     'v2_review_vs_required':metrics(review,expected),'conflicts':out['conflicts'],
                     'exact_required_match':mandatory==expected})
    report={'scope':'Six hand-authored structured fixtures, not a natural-language benchmark.',
            'baseline':'Pinned v1 character-overlap candidate gate; v1 LLM classification NOT executed.',
            'v2':'Structured contracts with heuristic review weights; no live model calls.',
            'limitations':['Fixtures were authored with the engine task in mind; not held-out evidence.',
                           'Mandatory repair and review candidates are distinct outputs.',
                           'No claim about extraction accuracy, prose quality or publication readiness.'],
            'cases':rows,'exact_matches':sum(r['exact_required_match'] for r in rows),'case_count':len(rows)}
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'exact_matches':report['exact_matches'],'case_count':report['case_count'],'output':str(out)}))
    if report['exact_matches']!=len(rows):raise SystemExit(1)


if __name__=='__main__':main()
