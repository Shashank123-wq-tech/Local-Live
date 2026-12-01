"""Local Live evaluation utilities. Never loads an .env file."""
import hashlib
import json
import math
from pathlib import Path
from datetime import datetime, timezone

DAYS = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday']
FACT_FIELDS = ['Service Name','Service Type','Service Address','Rate',
               'About','Opening/Closing Time','Service URL','Latitude','Longitude']

def now():
    return datetime.now(timezone.utc).isoformat()

def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def object_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     default=str).encode('utf-8')).hexdigest()

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def read_jsonl(path):
    with Path(path).open(encoding='utf-8-sig') as f:
        return [json.loads(line) for line in f if line.strip()]

def write_json(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    tmp.replace(path)

def write_jsonl(path, values):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        for value in values:
            f.write(json.dumps(value, ensure_ascii=False, default=str) + '\n')
    tmp.replace(path)

def doc_id(doc):
    value = doc.get('_id')
    if isinstance(value, dict):
        value = value.get('$oid')
    if value is None or str(value) == '':
        raise ValueError('Missing or unsupported _id')
    return str(value)

def key(row):
    return str(row['collection']) + '/' + doc_id(row['document'])

def coords(doc):
    geo = doc.get('location') or {}
    xy = geo.get('coordinates')
    if isinstance(xy, list) and len(xy) == 2:
        lon, lat = xy
    else:
        lat, lon = doc.get('Latitude'), doc.get('Longitude')
    try:
        lat, lon = float(lat), float(lon)
        if math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180:
            return lat, lon
    except (TypeError, ValueError):
        pass
    return None

def distance_km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    v = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371.0088 * 2 * math.asin(math.sqrt(min(1, max(0, v))))

def rating(doc):
    try:
        v = float(doc['Rate'])
        return v if math.isfinite(v) and 0 <= v <= 5 else None
    except (KeyError, TypeError, ValueError):
        return None

def snapshot(root, verify_manifest=True):
    root = Path(root).resolve()
    retained = root / 'working_state' / 'retained.jsonl'
    if verify_manifest:
        mf = root / 'snapshot_manifest.json'
        manifest = read_json(mf)
        expected = (root / 'snapshot_manifest.sha256').read_text().strip().split()[0]
        if digest(mf) != expected:
            raise ValueError('Snapshot manifest hash mismatch')
        hashes = manifest.get('file_hashes')
        if not isinstance(hashes, dict) or not hashes:
            raise ValueError('Expected snapshot_manifest.json file_hashes mapping; inspect your manifest format')
        for relative, sha in hashes.items():
            p = (root / relative).resolve()
            if root not in p.parents:
                raise ValueError('Unsafe manifest path')
            if p.name.lower().startswith('.env'):
                raise ValueError('Refusing to read an environment file')
            if not isinstance(sha, str):
                raise ValueError('Expected SHA-256 strings in file_hashes')
            if digest(p) != sha:
                raise ValueError('File integrity failure: ' + relative)
        rel = 'working_state/retained.jsonl'
        if rel not in hashes:
            raise ValueError('Retained file not covered by snapshot manifest')
    rows = read_jsonl(retained)
    keys = [key(r) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError('Repeated collection-qualified IDs')
    quality_path=root/'working_state'/'quality_manifest.jsonl'
    if quality_path.exists():
        if verify_manifest and 'working_state/quality_manifest.jsonl' not in hashes:
            raise ValueError('Quality metadata is not covered by the snapshot manifest')
        quality_rows=read_jsonl(quality_path)
        by_key={r['key']:r for r in quality_rows}
        if len(by_key)!=len(quality_rows): raise ValueError('Repeated quality-manifest keys')
        for row in rows:
            if key(row) not in by_key: raise ValueError('Retained record lacks quality metadata: '+key(row))
            row['quality']=by_key[key(row)] # In memory only; original bytes and documents are unchanged.
    return rows, digest(retained)

def validate_specs(specs, collections, complete=True):
    seen = set()
    for q in specs:
        if q['id'] in seen: raise ValueError('Repeated query ID')
        seen.add(q['id'])
        if not q.get('query'): raise ValueError('Empty query')
        if complete:
            if not q.get('spec_reviewed'): raise ValueError(q['id'] + ': review the specification first')
            if not q.get('anchor_source'): raise ValueError(q['id'] + ': record how coordinates were verified')
            loc = q['location']
            if coords({'Latitude': loc['latitude'], 'Longitude': loc['longitude']}) is None:
                raise ValueError(q['id'] + ': invalid coordinates')
            if not 0 < float(q['radius_km']) <= 100:
                raise ValueError('Invalid radius')
            groups = q['groups']
            for group in groups:
                selected = group['acceptable_collections']
                if not selected or any(c not in collections for c in selected):
                    raise ValueError(q['id'] + ': select exact collection names from collections.json')
            if len({c for g in groups for c in g['acceptable_collections']}) != sum(len(g['acceptable_collections']) for g in groups):
                raise ValueError('Groups must have disjoint collections to avoid double counting')
    if len(specs) != 40:
        raise ValueError('Expected exactly 40 queries')
    from collections import Counter
    layout = Counter((q['geography'], q['difficulty']) for q in specs)
    if layout != {('toronto','easy'):15,('toronto','medium'):11,('toronto','longer'):4,
                  ('outside_toronto','easy'):5,('outside_toronto','medium'):4,('outside_toronto','longer'):1}:
        raise ValueError('Query distribution must be 20 easy / 15 medium / 5 longer; 30 Toronto / 10 outside')
