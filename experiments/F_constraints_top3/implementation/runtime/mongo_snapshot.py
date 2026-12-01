"""Import ONLY retained data into an isolated local MongoDB database."""
import argparse
from collections import defaultdict
from common import *


def connect(uri, name):
    from pymongo import MongoClient
    from pymongo.uri_parser import parse_uri
    if not name.startswith('locale_eval_'):
        raise ValueError('Evaluation database name must start with locale_eval_')
    info=parse_uri(uri)
    if any(host not in ('127.0.0.1','localhost','host.docker.internal','mongo') for host,port in info['nodelist']):
        raise ValueError('Only a local evaluation MongoDB is allowed; production/Atlas connections are rejected')
    client=MongoClient(uri,serverSelectionTimeoutMS=10000)
    client.admin.command('ping')
    return client,client[name]


def canonical(doc):
    from bson import json_util
    return json_util.dumps(doc,sort_keys=True,json_options=json_util.CANONICAL_JSON_OPTIONS)


def db_fingerprint(db):
    h=hashlib.sha256();counts={}
    for name in sorted(c for c in db.list_collection_names() if not c.startswith('_eval_')):
        docs=list(db[name].find());docs.sort(key=doc_id);counts[name]=len(docs)
        for doc in docs:
            h.update((name+'\n'+canonical(doc)+'\n').encode())
    return h.hexdigest(),counts


def import_snapshot(root,uri,name):
    from bson import json_util
    rows,sha=snapshot(root);client,db=connect(uri,name)
    try:
        if db.list_collection_names():
            meta=db['_eval_manifest'].find_one({'_id':'snapshot'})
            if not meta or meta['snapshot_sha256']!=sha: raise ValueError('Nonempty database has another snapshot or an incomplete import; choose a new database name')
            fp,counts=db_fingerprint(db)
            if fp!=meta['database_sha256']: raise ValueError('Existing database content changed')
            print('Existing database verified; nothing overwritten');return
        groups=defaultdict(list)
        for row in rows:
            if row['collection'].startswith('_eval_'): raise ValueError('Reserved collection prefix')
            groups[row['collection']].append(json_util.loads(json.dumps(row['document'])))
        h=hashlib.sha256()
        for collection,docs in sorted(groups.items()):
            docs.sort(key=doc_id)
            for d in docs: h.update((collection+'\n'+canonical(d)+'\n').encode())
            for start in range(0,len(docs),500): db[collection].insert_many(docs[start:start+500])
            db[collection].create_index([('location','2dsphere')])
        actual,counts=db_fingerprint(db)
        if actual!=h.hexdigest(): raise ValueError('MongoDB round-trip integrity failure')
        db['_eval_manifest'].insert_one({'_id':'snapshot','snapshot_sha256':sha,
            'database_sha256':actual,'counts':counts,'created_utc':now()})
        print(json.dumps({'database':name,'records':sum(counts.values()),'collections':len(counts),'integrity':'PASS'},indent=2))
    finally: client.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--snapshot',required=True)
    p.add_argument('--uri',default='mongodb://localhost:27018');p.add_argument('--database',default='locale_eval_candidate_v1')
    a=p.parse_args();import_snapshot(a.snapshot,a.uri,a.database)
