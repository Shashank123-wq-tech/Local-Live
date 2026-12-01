"""Established retrieval metrics + four official DeepEval metrics only.
No custom correctness metric, composite score, or noise score.
"""
import argparse, ast, hashlib, json, os, statistics, sys
from collections import Counter
from pathlib import Path

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def lines(p):return [json.loads(x) for x in Path(p).read_text(encoding='utf-8-sig').splitlines() if x.strip()]
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def retrieval(ids,relevant,k):
    hits=len(set(ids[:k]) & set(relevant))
    return {'precision_at_k':hits/k,'recall_at_k':hits/len(set(relevant)) if relevant else None}
def final_ids(t):
    if 'final_evidence_ids' in t:return t['final_evidence_ids'],None
    gs=t.get('generation_inputs',[])
    if not gs:return None,'no_generation'
    pool={}
    for r in t.get('retrievals',[]):
        for doc,key in zip(r.get('raw_documents',[]),r.get('ordered_document_ids',[])):
            pool.setdefault((doc.get('Service Name'),doc.get('Service Address')),set()).add(key)
    selected=[]
    for text in gs[-1].get('retrieval_context',[]):
        try:d=ast.literal_eval(text)
        except (ValueError,SyntaxError):return None,'context_not_document_list'
        if not isinstance(d,dict):return None,'context_not_document_list'
        key=d.get('document_key')
        if key:selected.append(key);continue
        matches=pool.get((d.get('Service Name'),d.get('Service Address')),set())
        if len(matches)!=1:return None,'ambiguous_or_missing_context_identity'
        selected.append(next(iter(matches)))
    return selected,None

def main():
    p=argparse.ArgumentParser();p.add_argument('--evaluation',required=True);p.add_argument('--traces',required=True);p.add_argument('--out',required=True)
    p.add_argument('--answer-stage',choices=['final','draft'],default='final');p.add_argument('--k',type=int,default=3);p.add_argument('--judge-model');p.add_argument('--ids',nargs='*');p.add_argument('--allow-provisional',action='store_true')
    a=p.parse_args();root=Path(a.evaluation);refpath=root/'references.jsonl';rh=sha(refpath);mf=read(root/'reference_manifest.json')
    if rh!=mf['references_sha256']:raise SystemExit('Reference hash mismatch')
    refs=lines(refpath)
    if a.ids:refs=[r for r in refs if r['id'] in a.ids]
    if not refs or a.k<1:raise SystemExit('No selected queries or invalid k')
    unreviewed=[r['id'] for r in refs if r.get('reviewed') is not True or r.get('query_spec',{}).get('spec_reviewed') is not True]
    if unreviewed and not a.allow_provisional:raise SystemExit('Unreviewed benchmark. Review first or explicitly use --allow-provisional for diagnostics.')
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    constructors={}
    version=None
    if a.judge_model:
        os.environ['DEEPEVAL_TELEMETRY_OPT_OUT']='YES'
        import dotenv
        dotenv.load_dotenv=lambda *x,**k:False;dotenv.dotenv_values=lambda *x,**k:{}
        def guard(event,args):
            if event=='open' and args and isinstance(args[0],(str,bytes,os.PathLike)) and Path(os.fsdecode(args[0])).name.lower().startswith('.env'):raise PermissionError('No .env access')
        sys.addaudithook(guard)
        from deepeval.metrics import ContextualPrecisionMetric,ContextualRecallMetric,AnswerRelevancyMetric,FaithfulnessMetric
        from deepeval.test_case import LLMTestCase
        from importlib.metadata import version as pv
        version=pv('deepeval')
        constructors={'answer_relevancy':AnswerRelevancyMetric,'faithfulness':FaithfulnessMetric,
                      'contextual_precision':ContextualPrecisionMetric,'contextual_recall':ContextualRecallMetric}
    rows=[];modes=set()
    for ref in refs:
        path=Path(a.traces)/f"{ref['id']}.json"
        row={'id':ref['id'],'status':'missing_trace','metrics':{},'judge':{}}
        if not path.exists():rows.append(row);continue
        t=read(path)
        if t.get('reference_sha256')!=rh:raise ValueError(ref['id']+': trace/reference mismatch')
        if t.get('snapshot_sha256') and t['snapshot_sha256']!=ref['snapshot_sha256']:raise ValueError('Snapshot mismatch')
        row.update(status=t['status'],trace_sha256=sha(path),elapsed_seconds=t.get('elapsed_seconds'))
        if t.get('mode'):modes.add(t['mode'])
        searches=t.get('category_searches',[])
        if searches:
            cats=searches[0]['ordered_collections'];accepted=set(ref['acceptable_collections'])
            ranks=[i for i,c in enumerate(cats[:3],1) if c in accepted]
            row['metrics'].update(hit_at_1=int(bool(cats) and cats[0] in accepted),hit_at_3=int(bool(ranks)),rr_at_3=1/min(ranks) if ranks else 0.)
        rs=t.get('retrievals',[])
        if rs:
            vals=retrieval(rs[0]['ordered_document_ids'],ref['reference_document_ids'],a.k)
            row['metrics'].update({'initial_'+k:v for k,v in vals.items()})
            allids={k for r in rs for k in r.get('ordered_document_ids',[])}
            relevant=set(ref['reference_document_ids'])
            row['metrics']['candidate_recall']=len(allids&relevant)/len(relevant) if relevant else None
        ids,why=final_ids(t);row['final_identity_status']=why or 'resolved'
        if ids is not None:
            row['final_evidence_ids']=ids
            row['metrics'].update({'final_'+k:v for k,v in retrieval(ids,ref['reference_document_ids'],a.k).items()})
        row['usage']={'prompt_tokens':0,'completion_tokens':0,'reasoning_tokens':0}
        for call in t.get('llm_calls',[]):
            output=call.get('output') or {};usage=(output.get('response_metadata') or {}).get('token_usage') or {}
            for key in ('prompt_tokens','completion_tokens'):row['usage'][key]+=usage.get(key,0) or 0
            row['usage']['reasoning_tokens']+=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens',0) or 0
        if a.judge_model:
            gs=t.get('generation_inputs',[])
            ctx=t.get('reviewer_inputs',{}).get('retrieval_context')
            if ctx is None:ctx=gs[-1].get('retrieval_context',[]) if gs else []
            answer=(t.get('actual_output') if a.answer_stage=='final' else t.get('draft_output')) or ''
            for name,constructor in constructors.items():
                skip=None
                if t['status']!='ok' or not answer:skip='not_scored_workflow_incomplete'
                elif name!='answer_relevancy' and not ctx:skip='not_applicable_no_context'
                elif name.startswith('contextual_') and not ref['answerable']:skip='not_applicable_no_positive_reference'
                elif sum(len(x) for x in ctx)>120000:skip='context_too_large_not_truncated'
                if skip:row['judge'][name]={'status':skip,'score':None};continue
                try:
                    case=LLMTestCase(input=ref['query'],actual_output=answer,expected_output=ref['expected_output'],retrieval_context=ctx)
                    metric=constructor(model=a.judge_model,async_mode=False,include_reason=True)
                    metric.measure(case)
                    row['judge'][name]={'status':'ok','score':metric.score,'reason':metric.reason,'evaluation_cost':getattr(metric,'evaluation_cost',None)}
                except Exception as exc:row['judge'][name]={'status':'judge_error','score':None,'error_type':type(exc).__name__}
        rows.append(row);(out/f"{ref['id']}.json").write_text(json.dumps(row,indent=2));print(ref['id'],row['status'],flush=True)
    summary={'queries':len(rows),'k':a.k,'unreviewed_ids':unreviewed,'status_counts':dict(Counter(r['status'] for r in rows)),
             'modes':sorted(modes),'judge_model':a.judge_model,'deepeval_version':version,'metrics':{},'judge_metrics':{},
             'notes':['RR@3 averaged over queries is MRR@3.','Initial metrics use first collection retrieval. Final metrics use context identity where resolvable.',
                      'Candidate recall is recall over the union of raw retrieved document IDs; not final Recall@k.',
                      'Fixed-k precision penalizes unfilled slots. Empty relevance set: recall undefined.',
                      'Quality means are conditional on valid scores. Report workflow status separately.',
                      'No custom correctness, composite quality or noise metric is computed.']}
    for field,target in [('metrics','metrics'),('judge','judge_metrics')]:
        for name in sorted({k for row in rows for k in row[field]}):
            values=[row[field][name] if field=='metrics' else row[field][name].get('score') for row in rows if name in row[field]]
            values=[x for x in values if x is not None]
            summary[target]['mrr_at_3' if name=='rr_at_3' else name]={'mean':statistics.mean(values) if values else None,'scored_n':len(values),'total_n':len(rows)}
    (out/'summary.json').write_text(json.dumps(summary,indent=2))
    (out/'results.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
    (out/'scoring_config.json').write_text(json.dumps({'reference_sha256':rh,'judge_model':a.judge_model,'answer_stage':a.answer_stage,'deepeval_version':version,'scorer_sha256':sha(__file__),'k':a.k},indent=2))
    print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
