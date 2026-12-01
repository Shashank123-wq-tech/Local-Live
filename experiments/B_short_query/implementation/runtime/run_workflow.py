"""Trace the uploaded LangGraph code in a controlled, snapshot-only evaluation.

Two modes: fixed_anchor_graph preserves classifier decisions; controlled_iot forces
IoT after classification. Neither tests the deployed HTTP/auth/geocoder/persistence.
.env files and production databases are deliberately never used.
"""
import argparse
import ast
import copy
import getpass
import importlib
import importlib.metadata
import logging
import os
from pathlib import Path
import random
import subprocess
import sys
import time
import types
from common import *
from mongo_snapshot import connect, db_fingerprint

class ExternalRoute(Exception): pass

def deny_env_reads(event, args):
    if event=='open' and args and isinstance(args[0], (str,bytes,os.PathLike)):
        if Path(os.fsdecode(args[0])).name.lower().startswith('.env'):
            raise PermissionError('Evaluation refuses to read environment files')

def serialize(value):
    if isinstance(value,dict):
        return {str(k):serialize(v) for k,v in value.items() if k!='photo_url'}
    if isinstance(value,(list,tuple)): return [serialize(v) for v in value]
    if hasattr(value,'content'):
        return {'type':getattr(value,'type',type(value).__name__),'content':value.content,
                'response_metadata':serialize(getattr(value,'response_metadata',{}))}
    if isinstance(value,(str,int,float,bool)) or value is None: return value
    return str(value)

def contexts(text):
    try:
        items=ast.literal_eval(text)
        if isinstance(items,list): return [repr(x) for x in items]
    except (ValueError,SyntaxError): pass
    return [text] if text else []

def source_hashes(backend):
    paths=list((backend/'src').rglob('*.py')) + [backend/'requirements_pip.txt',
        backend/'src/vector_db/assets/Services_description_V2.txt']
    result = {str(p.relative_to(backend)).replace('\\','/'):digest(p) for p in sorted(paths) if p.is_file()}
    for p in sorted(Path(__file__).parent.glob('*.py')):
        result['runtime/' + p.name] = digest(p)
    result['runtime/lab_config.json'] = digest(Path(__file__).parent/'lab_config.json')
    return result

def safe_error(exc):
    s=f'{type(exc).__name__}: {exc}'
    for k,v in os.environ.items():
        if v and any(x in k for x in ('KEY','TOKEN','SECRET','PASSWORD','URL')) and len(v)>5:
            s=s.replace(v,'[REDACTED]')
    return s[:1500]

class Harness:
    def __init__(self,args,ref,trace):
        self.a=args;self.ref=ref;self.q=ref['query_spec'];self.trace=trace;self.active='setup'
        self.cache=Path(args.cache).resolve();self.cache.mkdir(parents=True,exist_ok=True)
        self.backend=Path(args.backend).resolve()
        self.client,self.db=connect(args.mongo_uri,args.database)
        meta=self.db['_eval_manifest'].find_one({'_id':'snapshot'})
        if not meta or meta['snapshot_sha256']!=ref['snapshot_sha256']:
            raise ValueError('Evaluation MongoDB snapshot differs from reference snapshot')
        fp,counts=db_fingerprint(self.db)
        if fp!=meta['database_sha256']: raise ValueError('Evaluation MongoDB changed after import')
        trace['database_sha256']=fp
        self.bootstrap()

    def install(self,name,**attributes):
        m=types.ModuleType(name)
        for k,v in attributes.items(): setattr(m,k,v)
        sys.modules[name]=m

    def bootstrap(self):
        sys.addaudithook(deny_env_reads)
        # Suppress explicitly coded load_dotenv calls; additionally guard file opens.
        import dotenv
        dotenv.load_dotenv=lambda *a,**k: False
        dotenv.dotenv_values=lambda *a,**k: {}
        os.environ['LANGCHAIN_TRACING_V2']='false';os.environ['LANGSMITH_TRACING']='false'
        # Do not permit original DB modules to connect to production.
        for var in ('MONGODB_URL','POSTGRES_URL','GOOGLE_MAPS_API_KEY','TAVILY_API_KEY'):
            os.environ.pop(var,None)
        sys.path.insert(0,str(self.backend/'src'))
        self.install('mongo_db.database_connection',get_nearByPlaces=self.nearby)
        def coverage(city,country):
            result=(str(city).casefold()==self.q['city'].casefold() and str(country).casefold()==self.q['country'].casefold())
            self.trace['coverage_calls'].append({'city':city,'country':country,'result':result,'fixture':True})
            return result
        class Finder:
            def process_location_query(inner,data):
                self.trace['location_calls'].append(serialize(data))
                return self.location()
        self.install('sensorsconnect_coverage.geography_db',check_city_country_exists=coverage)
        self.install('sensorsconnect_coverage.location_finder',finder=Finder())
        def block(name):
            def f(state):
                self.trace['route'].append(name)
                raise ExternalRoute(name+': external retrieval disabled for frozen-snapshot evaluation')
            return f
        self.install('agents.google_maps',GoogleMaps=block('GoogleMaps'))
        self.install('agents.scrapper',scrapper=block('scrapper'))
        # generator_agent constructs this object but never uses it; no fake API key.
        class UnusedTavily:
            def __init__(self,*a,**k): pass
            def invoke(self,*a,**k): raise ExternalRoute('Unexpected unused Tavily tool invocation')
        self.install('langchain_community.tools.tavily_search',TavilySearchResults=UnusedTavily)
        code=source_hashes(self.backend);self.trace['backend_source_hashes']=code
        os.environ['MILVUS_DB_PATH']=str(self.cache/'services.db')
        v=importlib.import_module('vector_db.vector_database')
        signature={'catalog_sha256':digest(v.SERVICES_FILE),'model':v.OPENAI_EMBEDDING_MODEL,
            'dimensions':v.DENSE_DIM,'collection':v.COLLECTION_NAME,'vector_source_sha256':digest(Path(v.__file__))}
        meta=self.cache/'vector_signature.json'
        if meta.exists() and read_json(meta)!=signature: raise ValueError('Embedding/catalog signature changed; choose a fresh cache directory')
        if not meta.exists() and (self.cache/'services.db').exists(): raise ValueError('Unattested vector cache; choose a fresh cache directory')
        write_json(meta,signature);self.trace['embedding']=signature
        original_embed=v._embed
        def embed(texts):
            token=object_hash({'signature':signature,'texts':texts});path=self.cache/'embeddings'/f'{token}.json'
            if path.exists(): return read_json(path)
            value=original_embed(texts);write_json(path,value);return value
        v._embed=embed
        expected=len(v.parse_services(Path(v.SERVICES_FILE).read_text(encoding='utf-8')))
        mc=v._get_client()
        if mc.has_collection(v.COLLECTION_NAME):
            n=int(mc.get_collection_stats(v.COLLECTION_NAME)['row_count'])
            if n!=expected: v.vector_db_push_batch(force_rebuild=True)
        else: v.vector_db_push_batch()
        self.trace['indexed_services']=expected
        rec=importlib.import_module('serivce_recommender.sorting_serivces')
        # Fixed clock is explicit. Preserve original hour-formatting behavior.
        clock=datetime.fromisoformat(self.q['evaluation_time'])
        rec.getTimeDay=lambda: ((str(clock.hour%12)+' p.m') if clock.hour>12 else (str(clock.hour)+' a.m'),clock.strftime('%A'))
        # Optional endpoint override is recorded, never silently changed.
        if os.environ.get('EVAL_ORS_BASE_URL'):
            import openrouteservice
            rec.client=openrouteservice.Client(key=os.environ['ORS_API_KEY'],base_url=os.environ['EVAL_ORS_BASE_URL'])
        original_travel=rec.get_travelDurations
        def travel(lon,lat,result,profile='driving-car'):
            request={'origin':[lon,lat],'destinations':[x['location']['coordinates'] for x in result],
                     'profile':profile,'base_url':os.environ.get('EVAL_ORS_BASE_URL','library_default')}
            path=self.cache/'routing'/f'{object_hash(request)}.json'
            hit=path.exists()
            if hit: saved=read_json(path)
            else:
                values=original_travel(lon,lat,result,profile)
                if len(values)!=len(result) or any(x is None or x<0 for x in values):
                    raise ValueError('ORS returned missing/invalid durations; not replacing them with zero')
                saved={'request':request,'durations_seconds':values,'recorded_utc':now()};write_json(path,saved)
            self.trace['routing_calls'].append({**saved,'cache_hit':hit})
            return saved['durations_seconds']
        rec.get_travelDurations=travel
        self.graphmod=importlib.import_module('graph_init')
        self.gen=importlib.import_module('agents.generator_agent')
        self.review=importlib.import_module('agents.reviewer_agent')
        iot=importlib.import_module('agents.iot_engine');original_search=iot.vector_search
        def search(user_query,limit=3):
            result=original_search(user_query,limit)
            self.trace['category_searches'].append({'query':user_query,'limit':limit,'ordered_collections':result})
            return result
        iot.vector_search=search
        underlying=importlib.import_module('utils').llm
        class LLMProxy:
            def invoke(inner,prompt,*args,**kwargs):
                entry={'node':self.active,'prompt':serialize(prompt)}
                self.trace['llm_calls'].append(entry)
                result=underlying.invoke(prompt,*args,**kwargs);entry['output']=serialize(result)
                return result
        proxy=LLMProxy()
        for modname in ('utils','agents.assistant_agent','agents.generator_agent','agents.reviewer_agent'):
            importlib.import_module(modname).llm=proxy
        from lab_hooks import install
        install(self)
        for name in ('assistant_agent','IoT_engine','generator_agent','reviewer_agent','finalize_turn'):
            fn=getattr(self.graphmod,name)
            setattr(self.graphmod,name,self.wrap(name,fn))

    def location(self):
        loc=self.q['location']
        return {'city':self.q['city'],'country':self.q['country'],
                'coordinates':[loc['latitude'],loc['longitude']]}

    def nearby(self,lat,lon,collection_name,search_range=5000,limit=3):
        query={'location':{'$nearSphere':{'$geometry':{'type':'Point','coordinates':[lon,lat]},'$maxDistance':search_range}}}
        docs=list(self.db[collection_name].find(query).limit(limit))
        self.trace['retrievals'].append({'collection':collection_name,'origin':[lat,lon],
            'search_range_m':search_range,'limit':limit,
            'ordered_document_ids':[collection_name+'/'+doc_id(d) for d in docs],
            'raw_documents':serialize(copy.deepcopy(docs))})
        # Iterator has the same exhausted-after-first-pass behavior as the original cursor.
        return iter(docs)

    def wrap(self,name,fn):
        def wrapped(state):
            self.active=name;self.trace['route'].append(name)
            if name=='generator_agent':
                self.trace['generation_inputs'].append({'state':serialize(copy.deepcopy(state)),
                    'retrieval_context':contexts(state.get('context','')),
                    'retrieval_index':len(self.trace['retrievals'])-1})
            result=fn(state)
            if name=='assistant_agent':
                self.trace['classifier_output']=serialize(result)
                if self.a.mode=='controlled_iot':
                    result={**result,'call':'IoT_engine','query':self.ref['query'],
                            'location_finder_results':self.location(),'response':''}
                    self.trace['classifier_override']=True
            self.trace['node_outputs'].append({'node':name,'output':serialize(result)})
            return result
        return wrapped

    def run(self):
        state={'messages':[],'thread_summary':[],'query':self.ref['query'],'context':'','response':'',
            'call':'','node':'','places':[],'search_type':'text','user_location':self.q['location'],
            'location_finder_results':self.location(),'correlation_id':'eval-'+self.ref['id']}
        app=self.graphmod.initialize_graph().compile() # No graph.py; no checkpointer or API persistence.
        result=app.invoke(state,config={'recursion_limit':16})
        self.trace['actual_output']=result.get('response','')
        self.trace['places']=serialize(result.get('places',[]))
        self.trace['status']='ok' if self.trace['actual_output'] else 'empty_answer'

    def noise(self,baseline,rows):
        if baseline['status']!='ok' or not baseline['generation_inputs']:
            raise ValueError('Noise experiment requires a successful generation trace')
        if baseline['snapshot_sha256']!=self.ref['snapshot_sha256'] or baseline['reference_sha256']!=self.trace['reference_sha256']:
            raise ValueError('Noise baseline is from another dataset/reference release')
        if baseline['backend_source_hashes']!=self.trace['backend_source_hashes']:
            raise ValueError('Backend changed since baseline')
        if baseline['llm_model']!=self.trace['llm_model']: raise ValueError('LLM changed since baseline')
        self.trace['baseline_trace_sha256']=object_hash(baseline)
        if not self.ref.get('noise_reviewed') or not self.ref.get('noise_candidate_ids'):
            raise ValueError('Review and freeze distractor IDs in the reference pack before running noise')
        saved=baseline['generation_inputs'][-1]['state']
        if saved.get('node')!='IoT_engine': raise ValueError('This controlled-noise adapter is for IoT generation only')
        clean=ast.literal_eval(saved['context'])
        if not isinstance(clean,list) or not clean: raise ValueError('Expected nonempty list context')
        index={key(r):r for r in rows};extra=[]
        for k in self.ref['noise_candidate_ids']:
            d=copy.deepcopy(index[k]['document'])
            # Match source fields surviving the actual recommender; do not fabricate travel/occupancy.
            extra.append({f:d[f] for f in ('Service Name','Service Type','Service Address','Rate','Opening/Closing Time') if f in d})
        self.trace['noise_trials']=[]
        for trial in range(self.a.noise_repeats):
            rng=random.Random(self.a.seed+trial);mixed=copy.deepcopy(clean)
            positions=[]
            for distractor in extra:
                pos=rng.randrange(len(mixed)+1);positions.append(pos);mixed.insert(pos,distractor)
            pair={}
            # Alternate order to reduce time/order confounding. Both calls use the same clean state.
            for label in (('clean','noisy') if trial%2==0 else ('noisy','clean')):
                state=copy.deepcopy(saved);state['context']=repr(clean if label=='clean' else mixed)
                self.active='noise_'+label;before=len(self.trace['llm_calls'])
                out=self.gen.generator_agent(state)
                if not out.get('response'): raise ValueError('Noise generation returned no answer')
                # Original reviewer usually terminates immediately here; retain its real behavior.
                reviewed=self.review.reviewer_agent({**state,**out})
                if reviewed.get('call')!='END': raise ValueError('Noise component replay needs a full graph for this changed reviewer')
                pair[label]={'actual_output':out['response'],'context':state['context'],
                    'retrieval_context':contexts(state['context']),
                    'llm_call_indices':list(range(before,len(self.trace['llm_calls'])))}
            self.trace['noise_trials'].append({'trial':trial,'seed':self.a.seed+trial,
                'noise_ids':self.ref['noise_candidate_ids'],'insertion_positions':positions,**pair})
        self.trace['status']='ok'


def child(args):
    root=Path(args.evaluation);refs=read_jsonl(root/'references.jsonl');ref=next(r for r in refs if r['id']==args.one)
    mf=read_json(root/'reference_manifest.json')
    if digest(root/'references.jsonl')!=mf['references_sha256']: raise ValueError('Frozen references changed')
    dest=Path(args.out)/f'{args.one}.json'
    trace={'id':ref['id'],'query':ref['query'],'mode':args.mode,'created_utc':now(),
        'snapshot_sha256':ref['snapshot_sha256'],'reference_sha256':mf['references_sha256'],
        'llm_model':os.environ.get('LLM_MODEL'),'status':'started','actual_output':'',
        'route':[],'retrievals':[],'category_searches':[],'generation_inputs':[],
        'coverage_calls':[],'location_calls':[],'routing_calls':[],'llm_calls':[],'node_outputs':[],
        'packages':{d.metadata['Name']:d.version for d in importlib.metadata.distributions()},
        'controls':['fixed anchor coordinates','fixed clock','fixture city coverage',
            'local snapshot MongoDB','external retrieval blocked','no HTTP/auth/checkpointer',
            'cached external embeddings and routing; live Groq inference']}
    started=time.monotonic();h=None
    logging.disable(logging.CRITICAL)
    try:
        h=Harness(args,ref,trace)
        if args.noise_from:
            rows,sha=snapshot(args.snapshot)
            if sha!=ref['snapshot_sha256']: raise ValueError('Wrong noise snapshot')
            h.noise(read_json(Path(args.noise_from)/f'{ref["id"]}.json'),rows)
        else: h.run()
    except ExternalRoute as e:
        trace['status']='external_route_blocked';trace['error']=safe_error(e)
    except Exception as e:
        import traceback

        trace["status"] = "error"
        trace["error"] = safe_error(e)
        trace["error_frames"] = [
            {
                "file": frame.filename,
                "line": frame.lineno,
                "function": frame.name,
            }
            for frame in traceback.extract_tb(e.__traceback__)
        ]
        import traceback
        trace['error_frames'] = [
            {
                'file': frame.filename,
                'line': frame.lineno,
                'function': frame.name,
            }
            for frame in traceback.extract_tb(e.__traceback__)
        ]
    finally:
        trace['elapsed_seconds']=time.monotonic()-started
        write_json(dest,trace)
        if h: h.client.close()
    return 0 if trace['status']=='ok' else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for flag in ('backend','evaluation','out'):p.add_argument('--'+flag,required=True)
    p.add_argument('--mongo-uri',default='mongodb://host.docker.internal:27018')
    p.add_argument('--database',default='locale_eval_candidate_v1');p.add_argument('--cache',default='/work/cache')
    p.add_argument('--mode',choices=['fixed_anchor_graph','controlled_iot'],default='fixed_anchor_graph')
    p.add_argument('--ids',nargs='*');p.add_argument('--one');p.add_argument('--timeout',type=int,default=900)
    p.add_argument('--noise-from');p.add_argument('--snapshot');p.add_argument('--noise-repeats',type=int,default=3)
    p.add_argument('--seed',type=int,default=20261125);a=p.parse_args()
    if a.one: return child(a)
    if a.noise_from and not a.snapshot: p.error('--noise-from requires --snapshot')
    root=Path(a.evaluation);mf=read_json(root/'reference_manifest.json')
    if digest(root/'references.jsonl')!=mf['references_sha256']: raise ValueError('Reference integrity failure')
    for k in ('GROQ_API_KEY','OPENAI_API_KEY','ORS_API_KEY'):
        if not os.environ.get(k): os.environ[k]=getpass.getpass(k+' (hidden; not saved): ').strip()
        if not os.environ[k]: raise ValueError(k+' required')
    if not os.environ.get('LLM_MODEL'): os.environ['LLM_MODEL']=input('Groq model ID (use the same as your deployment): ').strip()
    Path(a.out).mkdir(parents=True,exist_ok=True)
    run_config={'references_sha256':mf['references_sha256'],'backend_source_hashes':source_hashes(Path(a.backend).resolve()),'llm_model':os.environ['LLM_MODEL'],'mode':a.mode,'noise_from':a.noise_from,'noise_repeats':a.noise_repeats,'seed':a.seed,'generator_tokens_env':os.environ.get('LAB_GENERATOR_TOKENS')}
    run_manifest=Path(a.out)/'run_manifest.json'
    if run_manifest.exists() and read_json(run_manifest)!=run_config:
        raise ValueError('Run settings/source changed; use a fresh --out directory')
    write_json(run_manifest,run_config)
    for ref in read_jsonl(root/'references.jsonl'):
        if a.ids and ref['id'] not in a.ids: continue
        dest=Path(a.out)/f'{ref["id"]}.json'
        if dest.exists():
            old=read_json(dest)
            if old.get('reference_sha256')!=mf['references_sha256'] or old.get('mode')!=a.mode:
                raise ValueError('Output belongs to a different run; select a fresh --out directory')
            print(ref['id'],'exists; preserved. Use a fresh --out for reruns.');continue
        cmd=[sys.executable,str(Path(__file__).resolve()),*sys.argv[1:],'--one',ref['id']]
        try:
            completed=subprocess.run(cmd,timeout=a.timeout)
            if not dest.exists(): write_json(dest,{'id':ref['id'],'status':'worker_failed','returncode':completed.returncode,'reference_sha256':mf['references_sha256'],'mode':a.mode})
        except subprocess.TimeoutExpired:
            write_json(dest,{'id':ref['id'],'status':'timeout','reference_sha256':mf['references_sha256'],'mode':a.mode,'timeout_seconds':a.timeout})
        print(ref['id'],read_json(dest)['status'],flush=True)
    print('Traces:',a.out)

if __name__=='__main__': sys.exit(main())
