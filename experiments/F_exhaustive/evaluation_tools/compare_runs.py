"""Paired query-level changes, with bootstrap intervals; never combines metrics."""
import argparse,json,random,statistics
from pathlib import Path

def read(p):return {r['id']:r for r in (json.loads(x) for x in Path(p).read_text().splitlines() if x.strip())}
def flatten(r):
    return {**r.get('metrics',{}),**{k:v.get('score') for k,v in r.get('judge',{}).items()}}
def main():
    p=argparse.ArgumentParser();p.add_argument('--a',required=True);p.add_argument('--b',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();dest=Path(a.out)
    if dest.exists():raise SystemExit('Output exists')
    ca=json.loads((Path(a.a)/'scoring_config.json').read_text());cb=json.loads((Path(a.b)/'scoring_config.json').read_text())
    for key in ('reference_sha256','k','judge_model','deepeval_version','scorer_sha256'):
        if ca.get(key)!=cb.get(key):raise SystemExit('Incomparable scoring configs: '+key)
    left=read(Path(a.a)/'results.jsonl');right=read(Path(a.b)/'results.jsonl')
    shared=sorted(left.keys()&right.keys());rng=random.Random(20261130);results={}
    names=sorted({k for i in shared for k in flatten(left[i])}|{k for i in shared for k in flatten(right[i])})
    for name in names:
        pairs=[(i,flatten(left[i]).get(name),flatten(right[i]).get(name)) for i in shared]
        pairs=[x for x in pairs if x[1] is not None and x[2] is not None]
        if not pairs:continue
        differences=[b-a for _,a,b in pairs];n=len(differences)
        samples=sorted(statistics.mean(rng.choices(differences,k=n)) for _ in range(2000)) if n>1 else None
        results[name]={'paired_n':n,'a_mean':statistics.mean(x[1] for x in pairs),'b_mean':statistics.mean(x[2] for x in pairs),
          'mean_change':statistics.mean(differences),'bootstrap_95_percent_interval':[samples[49],samples[1949]] if samples else None,
          'query_changes':{i:b-a for i,a,b in pairs}}
    report={'shared_query_count':len(shared),'only_a':sorted(left.keys()-right.keys()),'only_b':sorted(right.keys()-left.keys()),
      'metrics':results,'notes':['Intervals describe these development queries, not population generalization.','Bootstrap resamples queries, not individual judge claims.',
        'Not a significance guarantee; small n and multiple comparisons limit conclusions.','Missing scores excluded pairwise; inspect workflow status counts separately.']}
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
