import unittest
from lab.runtime266 import validate
class RuntimeTests(unittest.TestCase):
 def test_pending_is_explicit_and_never_has_value(self):
  m={"commit":"abc123","environment":"isolated","metrics":[{"name":"p95","state":"pending"},{"name":"startup","state":"measured","value":1.2,"source":"synthetic"}]}
  r=validate(m); self.assertEqual(r['status'],'pending_evidence'); self.assertEqual(r['counts']['pending'],1)
 def test_measured_needs_source_and_unique_names(self):
  with self.assertRaises(ValueError): validate({"commit":"a","environment":"x","metrics":[{"name":"p95","state":"measured","value":1}]})
  with self.assertRaises(ValueError): validate({"commit":"a","environment":"x","metrics":[{"name":"p95","state":"pending"},{"name":"p95","state":"pending"}]})
 def test_empty_metrics_is_reviewable_but_not_performance_claim(self):
  self.assertEqual(validate({"commit":"a","environment":"x","metrics":[]})['status'],'ready_for_review')
if __name__=='__main__': unittest.main()
