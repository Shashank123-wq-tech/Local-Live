"""Replay original generator on a saved generator state. No DB, embeddings, ORS or .env.
Compare budgets/reviewer on identical input state; hosted LLM remains stochastic.
Uses standard LangChain/Groq already present in your evaluation image.
"""
import argparse, ast, copy, hashlib, importlib, json, os, sys, time, types
from pathlib import Path

def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def deny(event,args):
    if event=='open' and args and isinstance(args[0],(str,bytes,os.PathLike)) and Path(os.fsdecode(args[0])).name.lower().startswith('.env'):
        raise PermissionError('No .env access')
def main():
    p=argparse.ArgumentParser();p.add_argument('--backend',required=True);p.add_argument('--trace',required=True)
    p.add_argument('--out',required=True);p.add_argument('--tokens',type=int,required=True);p.add_argument('--reviewer',action='store_true')
    a=p.parse_args();dest=Path(a.out)
    if dest.exists():raise SystemExit('Choose a new output file')
    src=json.loads(Path(a.trace).read_text());gens=src.get('generation_inputs',[])
    if not gens:raise SystemExit('No recorded generation state; cannot replay')
    state=copy.deepcopy(gens[-1]['state'])
    if state.get('node')!='IoT_engine':raise SystemExit('Replay supports IoT generation only')
    if src.get('lab_config',{}).get('structured'):raise SystemExit('Replay targets original generator traces A/B/C/D/E, not replacement structured generator')
    # Require same relevant production source bytes.
    backend=Path(a.backend)
    for rel in ('src/agents/generator_agent.py','src/utils.py','src/agents_prompt.py'):
        expected=src.get('backend_source_hashes',{}).get(rel)
        if not expected or digest(backend/rel)!=expected:raise SystemExit('Replay source mismatch: '+rel)
    sys.addaudithook(deny)
    import dotenv
    dotenv.load_dotenv=lambda *a,**k:False;dotenv.dotenv_values=lambda *a,**k:{}
    sys.path.insert(0,str(backend/'src'))
    os.environ['LLM_MODEL']=src['llm_model'];os.environ['LANGCHAIN_TRACING_V2']='false';os.environ['LANGSMITH_TRACING']='false'
    dummy=types.ModuleType('langchain_community.tools.tavily_search')
    dummy.TavilySearchResults=lambda *a,**k:None;sys.modules[dummy.__name__]=dummy
    from langchain_core.messages import HumanMessage,AIMessage,SystemMessage,ToolMessage
    cls={'human':HumanMessage,'ai':AIMessage,'system':SystemMessage}
    # Original get_thread uses query/thread_summary; reconstruct messages where possible.
    state['messages']=[cls[x['type']](content=x['content']) for x in state.get('messages',[]) if isinstance(x,dict) and x.get('type') in cls]
    gen=importlib.import_module('agents.generator_agent');base=gen.llm;calls=[]
    class Proxy:
        def invoke(self,prompt,*args,**kwargs):
            kwargs['max_tokens']=a.tokens
            out=base.invoke(prompt,*args,**kwargs)
            calls.append({'node':'generator_agent','output':{'content':out.content,'response_metadata':out.response_metadata}})
            return out
    gen.llm=Proxy();result={k:src.get(k) for k in ('id','query','snapshot_sha256','reference_sha256','llm_model')}
    result.update(mode='generation_replay',replay_source_sha256=digest(a.trace),tokens=a.tokens,
                  category_searches=[],retrievals=[],generation_inputs=[gens[-1]],llm_calls=calls)
    start=time.monotonic()
    try:
        out=gen.generator_agent(state);draft=out.get('response','');result['draft_output']=draft
        if a.reviewer and draft:
            response=base.invoke([SystemMessage(content='Correct only claims unsupported by the supplied evidence. Do not add outside facts. Do not equate retrieval failure with absence of places. Return the complete corrected answer.'),
                HumanMessage(content=json.dumps({'query':state['query'],'evidence':state.get('context',''),'draft':draft},ensure_ascii=False))],max_tokens=a.tokens)
            calls.append({'node':'reviewer_agent','output':{'content':response.content,'response_metadata':response.response_metadata}})
            result['reviewer_inputs']={'retrieval_context':gens[-1]['retrieval_context']}
            result['actual_output']=response.content
        else:result['actual_output']=draft
        result['status']='ok' if result['actual_output'] else 'empty_answer'
    except Exception as exc:result.update(status='error',error_type=type(exc).__name__,actual_output='')
    result['elapsed_seconds']=time.monotonic()-start
    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_text(json.dumps(result,indent=2,default=str))
    print(result['id'],result['status'],dest)
if __name__=='__main__':main()
