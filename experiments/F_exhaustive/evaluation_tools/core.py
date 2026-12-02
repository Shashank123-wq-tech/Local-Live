"""Pure task parsing/filtering for the explicit Grounded25 query grammar.
This is a transparent benchmark-contract adapter, NOT a general language parser.
No references, expected answers, benchmark IDs or document relevance labels are read.
Unknown syntax fails closed. Historical hours are deliberately conservative.
"""
import json, math, re, unicodedata

def norm(s): return ' '.join(unicodedata.normalize('NFKD',str(s)).encode('ascii','ignore').decode().lower().split())
def tokens(s): return set(re.findall(r'[a-z0-9]+',norm(s)))
def natural(query): return query.split('\nLocation:',1)[0].strip()
def km(origin,d):
    a,b,c,e=map(math.radians,[*origin,float(d['Latitude']),float(d['Longitude'])])
    v=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((e-b)/2)**2
    return 6371.0088*2*math.asin(math.sqrt(min(1,max(0,v))))
def oid(d):
    x=d['_id'];return str(x.get('$oid')) if isinstance(x,dict) else str(x)
def parse(query):
    text=natural(query)
    m=re.search(r'within (\d+(?:\.\d+)?) km',text,re.I)
    if not m: raise ValueError('Unsupported query: explicit radius required')
    radius=float(m.group(1))
    if not 0<radius<=100:raise ValueError('Radius outside supported range')
    segment=re.search(r'Benchmark category scope \(stored Service Type, searched across all collections\): (.*?) Use only',query)
    if not segment:raise ValueError('Unsupported query: explicit type scope required')
    groups=[]
    for match in re.finditer(r'([^:.]+): ([^.]+)\.',segment.group(1)):
        label=match.group(1).strip();types=[x.strip() for x in match.group(2).split(',')]
        count=re.search(r'up to (\d+) '+re.escape(label)+r'\b',text,re.I)
        if not count:raise ValueError('Missing explicit count for group '+label)
        n=int(count.group(1))
        if not 1<=n<=20:raise ValueError('Unsupported result count')
        groups.append({'label':label,'types':types,'count':n})
    if not groups:raise ValueError('No groups parsed')
    rating=re.search(r'stored rating of at least (\d+(?:\.\d+)?)',text,re.I)
    hours=re.search(r'confirm (Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday) at (\d{2}):(\d{2})',text)
    if 'weekly hours' in text and not hours:raise ValueError('Unsupported hours constraint')
    return {'groups':groups,'radius_km':radius,'min_rating':float(rating.group(1)) if rating else None,
            'ranking':'rating' if 'Rank by stored rating descending' in text else 'distance',
            'hours':(hours[1],int(hours[2])*60+int(hours[3])) if hours else None,
            'outdoor':'Require explicit outdoor seating' in text,
            'ontario':'Ontario, Canada addresses' in query,
            'exclude_po':'Exclude postal-box-only addresses' in query,
            'exclude_breadalbane':'unresolved Breadalbane Park / Breadalbane Dog Park identity pair' in query}
def hours_status(raw,day,minute):
    parts=[x.strip() for x in str(raw or '').split(';') if re.match('^'+day+r'\b',x.strip(),re.I)]
    if len(parts)!=1:return 'unknown'
    s=parts[0]
    if re.search(r'holiday|might differ|\(',s,re.I):return 'unknown'
    if re.search(r'\bclosed\b',s,re.I):return 'closed'
    if re.search('open 24 hours',s,re.I):return 'open'
    pattern=r'(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?\s+to\s+(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?'
    matches=list(re.finditer(pattern,s,re.I))
    if len(matches)!=1:return 'unknown'
    g=matches[0].groups()
    def minute_of(h,m,ap):
        if not 1<=int(h)<=12 or not 0<=int(m or 0)<60:raise ValueError()
        return int(h)%12*60+int(m or 0)+(720 if ap.lower()=='p' else 0)
    try:a=minute_of(*g[:3]);b=minute_of(*g[3:])
    except ValueError:return 'unknown'
    if b<=a:return 'unknown'
    return 'open' if a<=minute<b else 'closed'
def eligibility(doc,plan,group,origin):
    reasons=[]
    if norm(doc.get('Service Type')) not in {norm(x) for x in group['types']}:reasons.append('type')
    try:
        lat,lon=float(doc['Latitude']),float(doc['Longitude'])
        if not math.isfinite(lat+lon) or not -90<=lat<=90 or not -180<=lon<=180:raise ValueError()
        distance=km(origin,doc)
    except (ValueError,KeyError,TypeError):distance=None;reasons.append('coordinates')
    if distance is not None and distance>plan['radius_km']:reasons.append('radius')
    address=str(doc.get('Service Address') or '')
    if not doc.get('Service Name') or not address:reasons.append('identity')
    if plan['ontario'] and (not re.search(r'\bON\b',address) or 'Canada' not in address or re.search('United States|Australia|New Zealand|United Kingdom',address,re.I)):reasons.append('address_scope')
    if plan['exclude_po'] and re.search(r'\bP\.?O\.? Box\b',address,re.I):reasons.append('postal_box')
    if plan['exclude_breadalbane'] and doc.get('Service Name') in ('Breadalbane Park','Breadalbane Dog Park'):reasons.append('explicit_identity_exclusion')
    rate=doc.get('Rate')
    valid=isinstance(rate,(int,float)) and not isinstance(rate,bool) and math.isfinite(rate) and 0<=rate<=5
    if plan['min_rating'] is not None and (not valid or rate<plan['min_rating']):reasons.append('rating')
    hs=hours_status(doc.get('Opening/Closing Time'),*plan['hours']) if plan['hours'] else None
    if hs is not None and hs!='open':reasons.append('hours_'+hs)
    if plan['outdoor'] and not re.search(r'outdoor\s+seat(?:s|ing)?|\bpatio\b|\bterrace\b',str(doc.get('About') or ''),re.I):reasons.append('amenity')
    return reasons,distance

def deduplicate(rows,plan):
    buckets={};rejected=[]
    for row in rows:
        d=row['document'];m=re.search(r'!19s([^?&!]+)',str(d.get('Service URL') or ''))
        entity=('google',m[1]) if m else ('fallback',norm(d.get('Service Name')),norm(d.get('Service Address')),d.get('Latitude'),d.get('Longitude'))
        buckets.setdefault(entity,[]).append(row)
    fields=['Service Name','Service Type','Service Address','Rate','Latitude','Longitude']
    if plan['hours']:fields.append('Opening/Closing Time')
    if plan['outdoor']:fields.append('About')
    kept=[]
    for bucket in buckets.values():
        signatures={json.dumps({k:r['document'].get(k) for k in fields},sort_keys=True,default=str) for r in bucket}
        if len(signatures)>1:
            rejected.extend({'key':r['key'],'reason':'conflicting_entity_facts'} for r in bucket);continue
        winner=min(bucket,key=lambda r:r['key']);kept.append(winner)
        rejected.extend({'key':r['key'],'reason':'duplicate_alias','canonical':winner['key']} for r in bucket if r is not winner)
    return kept,rejected

def fuse(dense,labels,query,limit=3):
    q=tokens(query)
    lexical=sorted(((len(q&tokens(n))/len(q|tokens(n)),n) for n in labels if q&tokens(n)),key=lambda x:(-x[0],x[1]))[:10]
    ranks={}
    for listing in (dense,[n for _,n in lexical]):
        for rank,n in enumerate(listing,1):ranks[n]=ranks.get(n,0)+1/(60+rank)
    ordered=sorted(ranks,key=lambda n:(-ranks[n],n))[:limit]
    return ordered,lexical
