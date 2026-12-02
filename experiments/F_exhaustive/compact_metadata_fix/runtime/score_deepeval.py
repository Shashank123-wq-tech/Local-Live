"""Score stored traces in a separate environment; never reruns the application."""
import argparse
from collections import Counter, defaultdict
import csv
import getpass
import importlib.metadata
import os
from pathlib import Path
import statistics
import sys
from common import *


def deterministic(ref, trace):
    generations=trace.get('generation_inputs',[])
    index=generations[-1].get('retrieval_index',-1) if generations else -1
    retrievals=trace.get('retrievals',[])
    r=retrievals[index] if 0<=index<len(retrievals) else {}
    ordered=r.get('ordered_document_ids',[]);unique=set(ordered)
    relevant=set(ref['reference_document_ids']);preferred=set(ref.get('preferred_document_ids',[]))
    hits=len(unique & relevant)
    return {'returned_document_count':len(ordered),'unique_returned_document_count':len(unique),
        'document_precision':hits/len(unique) if unique else None,
        'document_recall_all_qualifying':hits/len(relevant) if relevant else None,
        'preferred_document_recall':len(unique & preferred)/len(preferred) if preferred else None,
        'out_of_scope_or_nonqualifying_ids':sorted(unique-relevant),
        'category_top1_acceptable':(trace['category_searches'][-1]['ordered_collections'][0] in ref['acceptable_collections'])
          if trace.get('category_searches') and trace['category_searches'][-1]['ordered_collections'] else None}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--evaluation',required=True)
    p.add_argument('--traces',required=True);p.add_argument('--out',required=True)
    p.add_argument('--judge-model',required=True);p.add_argument('--threshold',type=float,default=.7)
    p.add_argument('--ids',nargs='*');p.add_argument('--noise',action='store_true')
    p.add_argument('--max-context-chars',type=int,default=120000)
    a=p.parse_args();root=Path(a.evaluation);out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    mf=read_json(root/'reference_manifest.json')
    if digest(root/'references.jsonl')!=mf['references_sha256']: raise ValueError('Reference hash mismatch')
    if not os.environ.get('OPENAI_API_KEY'):os.environ['OPENAI_API_KEY']=getpass.getpass('OpenAI judge API key (hidden; not saved): ').strip()
    # Libraries must not load credentials from repository .env files.
    import dotenv
    dotenv.load_dotenv=lambda *a,**k:False
    dotenv.dotenv_values=lambda *a,**k:{}
    def guard(event,args):
        if event=='open' and args and isinstance(args[0],(str,bytes,os.PathLike)) and Path(os.fsdecode(args[0])).name.lower().startswith('.env'):
            raise PermissionError('Evaluation refuses .env reads')
    sys.addaudithook(guard)
    os.environ['DEEPEVAL_TELEMETRY_OPT_OUT']='YES'
    from deepeval.metrics import ContextualPrecisionMetric, ContextualRecallMetric, FaithfulnessMetric, AnswerRelevancyMetric, GEval
    from deepeval.test_case import LLMTestCase
    try: from deepeval.test_case import SingleTurnParams as Params
    except ImportError: from deepeval.test_case import LLMTestCaseParams as Params
    common={'model':a.judge_model,'threshold':a.threshold,'async_mode':False}
    def correctness():
        return GEval(name='Snapshot correctness',evaluation_steps=[
            'Compare the actual answer against the reference answer and the query constraints.',
            'Check location/radius, requested category, rating threshold, requested count and ordering, and any required hours or amenities.',
            'Penalize unsupported facts and contradictory claims. Do not assume missing hours mean open or zero occupancy means measured emptiness.',
            'Accept equivalent wording. Acknowledge missing evidence when the reference requires it; distinguish historical snapshot facts from current verification.'
        ],evaluation_params=[Params.INPUT,Params.ACTUAL_OUTPUT,Params.EXPECTED_OUTPUT],**common)
    def measure(metric,case):
        try:
            metric.measure(case)
            return {'status':'ok','score':metric.score,'reason':metric.reason,
                'passed':bool(metric.is_successful()),'evaluation_cost':getattr(metric,'evaluation_cost',None)}
        except Exception as exc:
            # Do not print request URLs, headers, or credentials on failure.
            return {'status':'judge_error','score':None,'error_type':type(exc).__name__}
    config={'judge_model':a.judge_model,'threshold':a.threshold,'noise':a.noise,
        'deepeval_version':importlib.metadata.version('deepeval'),'references_sha256':mf['references_sha256']}
    runfile=out/'judge_config.json'
    if runfile.exists() and read_json(runfile)!=config: raise ValueError('Scoring configuration changed; choose a fresh --out')
    write_json(runfile,config)
    results=[]
    for ref in read_jsonl(root/'references.jsonl'):
        if a.ids and ref['id'] not in a.ids: continue
        path=Path(a.traces)/f'{ref["id"]}.json';save=out/f'{ref["id"]}.json'
        item={'id':ref['id'],'difficulty':ref['difficulty'],'geography':ref['geography'],'metrics':{},'status':'missing_trace'}
        if not path.exists(): results.append(item);continue
        trace=read_json(path);tracehash=digest(path)
        if trace.get('reference_sha256')!=mf['references_sha256']: raise ValueError('Trace/reference mismatch: '+ref['id'])
        if save.exists():
            previous=read_json(save)
            if previous.get('trace_sha256')!=tracehash: raise ValueError('Trace changed after scoring; use new output directory')
            results.append(previous);continue
        item.update(status=trace['status'],mode=trace.get('mode'),trace_sha256=tracehash,elapsed_seconds=trace.get('elapsed_seconds'))
        if trace['status']!='ok':
            write_json(save,item);results.append(item);continue
        if a.noise:
            trials=[]
            for trial in trace.get('noise_trials',[]):
                scored={'trial':trial['trial']}
                for label in ('clean','noisy'):
                    part=trial[label]
                    case=LLMTestCase(input=ref['query'],actual_output=part['actual_output'],expected_output=ref['expected_output'])
                    scored[label]=measure(correctness(),case)
                x=scored['clean']['score'];y=scored['noisy']['score']
                scored['correctness_drop']=x-y if x is not None and y is not None else None
                trials.append(scored)
            item['noise_trials']=trials
            deltas=[t['correctness_drop'] for t in trials if t['correctness_drop'] is not None]
            item['mean_correctness_drop']=statistics.mean(deltas) if deltas else None
            item['status']='ok' if trials else 'missing_noise_trials'
        else:
            item['deterministic']=deterministic(ref,trace)
            generations=trace.get('generation_inputs',[])
            ctx=generations[-1]['retrieval_context'] if generations else []
            answer=trace.get('actual_output','')
            if not answer:
                item['status']='empty_answer'
            elif sum(map(len,ctx))>a.max_context_chars:
                item['status']='context_too_large';item['note']='Not silently truncated; adjust explicit limit after inspecting token budget'
            else:
                # Exactly the ordered context visible to final generation, not reference evidence.
                case=LLMTestCase(input=ref['query'],actual_output=answer,
                    expected_output=ref['expected_output'],retrieval_context=ctx)
                metrics={'answer_relevancy':AnswerRelevancyMetric(include_reason=True,**common),
                         'snapshot_correctness':correctness()}
                if ctx:
                    metrics['faithfulness']=FaithfulnessMetric(include_reason=True,**common)
                    if ref['answerable']:
                        metrics['contextual_precision']=ContextualPrecisionMetric(include_reason=True,**common)
                        metrics['contextual_recall']=ContextualRecallMetric(include_reason=True,**common)
                    else:
                        for name in ('contextual_precision','contextual_recall'):
                            item['metrics'][name]={'status':'not_applicable_no_positive_reference','score':None}
                else:
                    for name in ('faithfulness','contextual_precision','contextual_recall'):
                        item['metrics'][name]={'status':'not_applicable_no_context','score':None}
                for name,metric in metrics.items(): item['metrics'][name]=measure(metric,case)
        write_json(save,item);results.append(item);print(ref['id'],'scored',flush=True)
    write_jsonl(out/'results.jsonl',results)
    summary={'queries_in_report':len(results),'status_counts':dict(Counter(r['status'] for r in results)),
        'metrics':{},'by_geography':{},'by_difficulty':{},
        'notes':['Means are over valid scores only. Status/missing/judge errors stay visible.',
        'Contextual recall is reference-claim coverage, not document recall.',
        'Faithfulness to erroneous context does not prove factual correctness.',
        'Noise experiment is paired generation/reviewer correctness degradation, not an official DeepEval NoiseSensitivityMetric.',
        'Fixed anchors/clock/coverage are controls; this is not deployed-system or live-geocoder evaluation.']}
    def aggregate(items):
        data=defaultdict(list)
        for r in items:
            for name,value in r.get('metrics',{}).items():
                if value.get('status')=='ok' and value.get('score') is not None: data[name].append(value['score'])
            if r.get('mean_correctness_drop') is not None: data['noise_mean_correctness_drop'].append(r['mean_correctness_drop'])
        return {k:{'mean':statistics.mean(v),'scored_n':len(v),'total_n':len(items)} for k,v in data.items()}
    summary['metrics']=aggregate(results)
    for field in ('geography','difficulty'):
        for value in sorted({r[field] for r in results}):summary['by_'+field][value]=aggregate([r for r in results if r[field]==value])
    write_json(out/'summary.json',summary)
    with (out/'scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
        names=sorted({k for r in results for k in r.get('metrics',{})})
        w=csv.DictWriter(f,fieldnames=['id','difficulty','geography','status','mode','elapsed_seconds',*names,'noise_mean_correctness_drop']);w.writeheader()
        for r in results:w.writerow({**{k:r.get(k) for k in ('id','difficulty','geography','status','mode','elapsed_seconds')},
            **{k:r.get('metrics',{}).get(k,{}).get('score') for k in names},'noise_mean_correctness_drop':r.get('mean_correctness_drop')})
    print(json.dumps(summary,indent=2))

if __name__=='__main__':main()
