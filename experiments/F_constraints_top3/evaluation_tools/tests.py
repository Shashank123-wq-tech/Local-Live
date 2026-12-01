"""Offline tests: no provider APIs, MongoDB, .env or DeepEval required."""
import copy,json,tempfile,unittest
from pathlib import Path
import core
from score_lab import retrieval,final_ids

Q='Find up to 3 dog parks within 5 km of the supplied location. List the nearest qualifying places first.\nLocation: latitude 43.65, longitude -79.38. Benchmark category scope (stored Service Type, searched across all collections): dog parks: Dog park. Use only the frozen retained snapshot and Ontario, Canada addresses without conflicting country labels. Exclude postal-box-only addresses and the unresolved Breadalbane Park / Breadalbane Dog Park identity pair.'
D={'_id':'1','Service Name':'Example park','Service Type':'Dog park','Service Address':'Toronto, ON, Canada','Latitude':43.65,'Longitude':-79.38,'Rate':4.5}
class Tests(unittest.TestCase):
    def test_parse(self):
        p=core.parse(Q);self.assertEqual(p['groups'][0]['types'],['Dog park']);self.assertEqual(p['radius_km'],5)
    def test_unknown_parse(self):
        with self.assertRaises(ValueError):core.parse('Recommend somewhere fun')
    def test_constraints(self):
        p=core.parse(Q);g=p['groups'][0]
        reasons,d=core.eligibility(D,p,g,(43.65,-79.38));self.assertEqual(reasons,[]);self.assertEqual(d,0)
        wrong={**D,'Service Type':'Indoor playground'};self.assertIn('type',core.eligibility(wrong,p,g,(43.65,-79.38))[0])
        far={**D,'Latitude':45};self.assertIn('radius',core.eligibility(far,p,g,(43.65,-79.38))[0])
    def test_hours(self):
        for text,status in [('Saturday, 9 a.m. to 5 p.m.','open'),('Saturday, 10 a.m. to 5 p.m.','closed'),('Saturday (holiday), 9 a.m. to 5 p.m.','unknown'),('Saturday, 9 to 5','unknown'),('Saturday, 10 p.m. to 2 a.m.','unknown')]:
            self.assertEqual(core.hours_status(text,'Saturday',540),status)
    def test_rating_unknown(self):
        p=core.parse(Q);p['min_rating']=4
        self.assertIn('rating',core.eligibility({**D,'Rate':None},p,p['groups'][0],(43.65,-79.38))[0])
    def test_dedup_conflicts(self):
        p=core.parse(Q);rows=[{'key':'a/1','document':D},{'key':'a/2','document':dict(D)}]
        kept,rejected=core.deduplicate(rows,p);self.assertEqual(len(kept),1)
        rows[1]['document']['Rate']=3;kept,rejected=core.deduplicate(rows,p);self.assertEqual(kept,[])
    def test_metrics(self):
        s=retrieval(['a','a','b'],['a','b','c','d'],3);self.assertAlmostEqual(s['precision_at_k'],2/3);self.assertEqual(s['recall_at_k'],.5)
        self.assertIsNone(retrieval([],[],3)['recall_at_k'])
    def test_context_ids_ambiguous(self):
        t={'retrievals':[{'raw_documents':[D,D],'ordered_document_ids':['a/1','b/1']}],
           'generation_inputs':[{'retrieval_context':[repr(D)]}]}
        self.assertEqual(final_ids(t)[1],'ambiguous_or_missing_context_identity')
    def test_rrf(self):
        r,_=core.fuse(['indoor playground','dog park'],['indoor playground','dog park'],'dog park',3)
        self.assertEqual(r[0],'dog park')
if __name__=='__main__':unittest.main()
