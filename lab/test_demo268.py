import unittest
from lab.demo268 import validate
class DemoTests(unittest.TestCase):
 def rows(self):
  return [{"scenario":"change-time","state":"verified","expected":"改时间","fallback":"保留原安排","evidence":"evidence/time"},{"scenario":"offline","state":"pending","expected":"断网","fallback":"显示离线","evidence":"pending/device"}]
 def test_pending_blocks_ready(self):
  r=validate(self.rows()); self.assertEqual(r['status'],'not_ready'); self.assertEqual(r['pending'],1)
 def test_unknown_or_missing_evidence_rejected(self):
  with self.assertRaises(ValueError): validate([{"scenario":"other","state":"verified","expected":"x","fallback":"y","evidence":"z"}])
  with self.assertRaises(ValueError): validate([{"scenario":"offline","state":"verified","expected":"x","fallback":"","evidence":"z"}])
 def test_all_verified_ready(self):
  row={"scenario":"cloud-off","state":"verified","expected":"云端关闭","fallback":"站内规则","evidence":"evidence/cloud"}
  self.assertEqual(validate([row])['status'],'ready')
if __name__=='__main__': unittest.main()
