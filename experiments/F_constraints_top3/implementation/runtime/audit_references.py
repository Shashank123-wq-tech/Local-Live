"""Read-only snapshot/reference linkage checks. Does NOT approve answers."""
import argparse,hashlib,json
from pathlib import Path

def jl(p):return [json.loads(x) for x in p.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('--snapshot',required=True);p.add_argument('--evaluation',required=True);p.add_argument('--out',required=True)
    a=p.parse_args();snapshot=Path(a.snapshot);root=Path(a.evaluation);out=Path(a.out)
    if out.exists():raise SystemExit('Output exists')
    source=snapshot/'working_state/retained.jsonl';snapshot_hash=sha(source)
    mf=json.loads((root/'reference_manifest.json').read_text());refs=jl(root/'references.jsonl')
    if sha(root/'references.jsonl')!=mf['references_sha256']:raise SystemExit('Reference hash mismatch')
    docs={};issues=[]
    for row in jl(source):
        d=row['document'];oid=d['_id'];oid=oid['$oid'] if isinstance(oid,dict) else str(oid);key=row['collection']+'/'+oid
        if key in docs:issues.append({'kind':'duplicate_snapshot_key','key':key})
        docs[key]=d
    for r in refs:
        if r['snapshot_sha256']!=snapshot_hash:issues.append({'id':r['id'],'kind':'snapshot_mismatch'})
        for key in r['reference_document_ids']:
            if key not in docs:issues.append({'id':r['id'],'kind':'missing_reference_document','key':key})
        for e in r.get('reference_evidence',[]):
            key=e['document_id'];d=docs.get(key)
            if d is None:issues.append({'id':r['id'],'kind':'missing_evidence_document','key':key});continue
            for field,value in e.get('facts',{}).items():
                if d.get(field)!=value:issues.append({'id':r['id'],'kind':'fact_mismatch','key':key,'field':field})
        if not set(r.get('preferred_document_ids',[]))<=set(r['reference_document_ids']):issues.append({'id':r['id'],'kind':'preferred_not_qualifying'})
    report={'records':len(docs),'queries':len(refs),'snapshot_sha256':snapshot_hash,'linkage_checks':'PASS' if not issues else 'FAIL',
      'unreviewed_ids':[r['id'] for r in refs if r.get('reviewed') is not True or r.get('query_spec',{}).get('spec_reviewed') is not True],
      'issues':issues,'limitations':['Does not establish completeness of relevant-ID sets, correctness of rankings, or support for every reference-answer claim.',
        'Does not certify real-world truth, rating provenance, or actual current hours. No approvals changed.']}
    out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
