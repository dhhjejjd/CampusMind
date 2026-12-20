import unittest
from lab.cost265 import summarize,validate
class CostTests(unittest.TestCase):
 def rows(self):
  return [
   {"case_id":"case-a01","group":"baseline","coordination_seconds":60,"model_calls":0,"cloud_cost_cents":0,"human_fallback":True,"resolved":True},
   {"case_id":"case-a02","group":"assistant","coordination_seconds":30,"model_calls":2,"cloud_cost_cents":3,"human_fallback":False,"resolved":True},
   {"case_id":"case-a03","group":"campus","coordination_seconds":45,"model_calls":1,"cloud_cost_cents":2,"human_fallback":True,"resolved":False},
  ]
 def test_keeps_cost_and_resolution_separate(self):
  r=summarize(self.rows()); self.assertEqual(r['status'],'insufficient_sample'); self.assertEqual(r['groups']['assistant']['model_calls'],2); self.assertEqual(r['groups']['assistant']['cost_per_resolved'],3.5)
 def test_rejects_negative_or_duplicate(self):
  bad=self.rows(); bad[0]['coordination_seconds']=-1
  with self.assertRaises(ValueError): validate(bad)
  bad=self.rows(); bad[1]['case_id']='case-a01'
  with self.assertRaises(ValueError): validate(bad)
 def test_empty_has_no_claim(self): self.assertEqual(summarize([])['status'],'insufficient_sample')
if __name__=='__main__': unittest.main()
