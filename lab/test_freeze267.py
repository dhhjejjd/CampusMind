import tempfile,unittest
from pathlib import Path
from lab.freeze267 import freeze
class FreezeTests(unittest.TestCase):
 def test_hashes_sorted_and_manual_state_visible(self):
  with tempfile.TemporaryDirectory() as d:
   Path(d,'b.txt').write_text('b'); Path(d,'a.txt').write_text('a')
   r=freeze(d,'a'*40,['b.txt','a.txt']); self.assertEqual([e['path'] for e in r['entries']],['a.txt','b.txt']); self.assertEqual(r['status'],'pending_manual_clearance')
 def test_rejects_path_escape_and_bad_sha(self):
  with tempfile.TemporaryDirectory() as d:
   Path(d,'a').write_text('a')
   with self.assertRaises(ValueError): freeze(d,'bad',['a'])
   with self.assertRaises(ValueError): freeze(d,'a'*40,['../a'])
if __name__=='__main__': unittest.main()
