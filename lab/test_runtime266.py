import unittest
try:
 from lab.runtime266 import validate
except ModuleNotFoundError:
 from runtime266 import validate
class RuntimeTests(unittest.TestCase):
 def test_pending_is_explicit_and_never_has_value(self):
  m={"commit":"abc123","environment":"isolated","metrics":[{"name":"p95","state":"pending"},{"name":"startup","state":"measured","value":1.2,"source":"synthetic"}]}
  r=validate(m); self.assertEqual(r['status'],'pending_evidence'); self.assertEqual(r['counts']['pending'],1)
 def test_measured_needs_source_and_unique_names(self):
  with self.assertRaises(ValueError): validate({"commit":"a","environment":"x","metrics":[{"name":"p95","state":"measured","value":1}]})
  with self.assertRaises(ValueError): validate({"commit":"a","environment":"x","metrics":[{"name":"p95","state":"pending"},{"name":"p95","state":"pending"}]})
 def test_empty_metrics_is_reviewable_but_not_performance_claim(self):
  self.assertEqual(validate({"commit":"a","environment":"x","metrics":[]})['status'],'ready_for_review')
 def test_measured_value_is_finite_nonnegative_and_source_is_text(self):
  base={"commit":"a","environment":"x","metrics":[{"name":"p95","state":"measured","value":1,"source":"log"}]}
  for value in (float('nan'),float('inf'),-1,True):
   with self.subTest(value=value):
    bad={**base,"metrics":[{**base['metrics'][0],"value":value}]}
    with self.assertRaises(ValueError): validate(bad)
  for source in ('', '  ', None, 7):
   with self.subTest(source=source):
    bad={**base,"metrics":[{**base['metrics'][0],"source":source}]}
    with self.assertRaises(ValueError): validate(bad)
if __name__=='__main__': unittest.main()
