"""Create a source-only isolated experiment; never reads .env or changes the repo."""
import argparse, ast, hashlib, json, shutil
from pathlib import Path

VARIANTS = {
    'A': {},
    'B_short_query': {'short_query': True},
    'C_whitespace': {'catalog_whitespace': True},
    'D_about': {'keep_about': True},
    'E_hybrid': {'short_query': True, 'hybrid': True},
    'F_constraints_top1': {'structured': True, 'category_count': 1},
    'F_constraints_top3': {'structured': True, 'category_count': 3},
    'F_exhaustive': {'structured': True, 'exhaustive': True},
    'G_budget': {'generator_tokens': 4096},
    'H_reviewer': {'reviewer': True},
    'COMBINED': {'structured': True, 'category_count': 3, 'hybrid': True,
                 'catalog_whitespace': True, 'generator_tokens': 4096, 'reviewer': True},
}

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Source differs from inspected version; ambiguous patch: '+old[:80])
    return text.replace(old,new)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo',required=True);p.add_argument('--out',required=True)
    p.add_argument('--variant',choices=VARIANTS,required=True)
    a=p.parse_args();repo=Path(a.repo);out=Path(a.out)
    if out.exists(): raise SystemExit('Output exists; choose a fresh directory.')
    src=repo/'backend/src';runtime=repo/'LocaleLive_Pilot_35/runtime'
    required=[src/'agents/iot_engine.py',runtime/'run_workflow.py',repo/'backend/requirements_pip.txt']
    if not all(x.is_file() for x in required): raise SystemExit('Missing backend or runtime files.')
    config=VARIANTS[a.variant];out.mkdir(parents=True)
    # Only allowlisted code, descriptions and requirements. No recursive copytree.
    for root,dest in [(src,out/'backend/src'),(runtime,out/'runtime')]:
        for path in root.rglob('*'):
            if path.is_symlink(): continue
            rel=path.relative_to(root)
            if any(x.startswith('.') or x in ('__pycache__','node_modules') for x in rel.parts): continue
            if path.is_file() and (path.suffix=='.py' or path.name in ('Services_description_V2.txt','requirements-judge.txt')):
                target=dest/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(path,target)
    shutil.copyfile(repo/'backend/requirements_pip.txt',out/'backend/requirements_pip.txt')
    here=Path(__file__).parent
    for name in ('lab_hooks.py','core.py','replay_generation.py','score_lab.py','compare_runs.py','audit_references.py'):
        shutil.copyfile(here/name,out/'runtime'/name)
    (out/'runtime/lab_config.json').write_text(json.dumps({'variant':a.variant,**config},indent=2))
    vector=out/'backend/src/vector_db/vector_database.py'
    if config.get('catalog_whitespace'):
        text=vector.read_text();text=replace_once(text,'lines[1].strip().replace("\\n", "")','" ".join(lines[1].split())');vector.write_text(text)
    rec=out/'backend/src/serivce_recommender/sorting_serivces.py'
    if config.get('keep_about'):
        text=rec.read_text();text=replace_once(text,'"Service URL", "About",','"Service URL",');rec.write_text(text)
    runner=out/'runtime/run_workflow.py';text=runner.read_text()
    anchor="        for name in ('assistant_agent','IoT_engine','generator_agent','reviewer_agent','finalize_turn'):"
    text=replace_once(text,anchor,'        from lab_hooks import install\n        install(self)\n'+anchor)
    text=replace_once(text, "'dimensions':v.DENSE_DIM,'collection':v.COLLECTION_NAME}", "'dimensions':v.DENSE_DIM,'collection':v.COLLECTION_NAME,'vector_source_sha256':digest(Path(v.__file__))}")
    # Record hooks/config too; original run_manifest otherwise omits these files.
    old="    return {str(p.relative_to(backend)).replace('\\\\','/'):digest(p) for p in sorted(paths) if p.is_file()}"
    new="""    result = {str(p.relative_to(backend)).replace('\\\\','/'):digest(p) for p in sorted(paths) if p.is_file()}
    for p in sorted(Path(__file__).parent.glob('*.py')):
        result['runtime/' + p.name] = digest(p)
    result['runtime/lab_config.json'] = digest(Path(__file__).parent/'lab_config.json')
    return result"""
    text=replace_once(text,old,new)
    # Explicit runner budgets must be captured even if provided through environment.
    text=replace_once(text,"'noise_repeats':a.noise_repeats,'seed':a.seed}","'noise_repeats':a.noise_repeats,'seed':a.seed,'generator_tokens_env':os.environ.get('LAB_GENERATOR_TOKENS')}")
    runner.write_text(text)
    for path in out.rglob('*.py'):ast.parse(path.read_text(encoding='utf-8-sig'),filename=str(path))
    hashes={str(x.relative_to(out)).replace('\\','/'):digest(x) for x in out.rglob('*') if x.is_file()}
    (out/'experiment_manifest.json').write_text(json.dumps({'variant':a.variant,'config':config,'files':hashes},indent=2))
    print(json.dumps({'created':str(out),'variant':a.variant,'files':len(hashes),'live_tested':False},indent=2))
if __name__=='__main__':main()
