import copy
import unittest
from lab.evidence242 import assess,TESTS,FIELDS


class Proof(unittest.TestCase):
    def test_missing_swapped_or_skipped(self):
        identity={k:'a'*64 for k in FIELDS}
        identity.update(commit='b'*40,model='fixture-1')
        records={k:dict(result='passed',identity=identity,report_sha256='d'*64) for k in TESTS}
        assess(identity, records)
        for item in TESTS:
            bad=copy.deepcopy(records)
            bad[item]['result']='skipped'
            self.assertRaises(ValueError,assess,identity,bad)
            del bad[item]
            self.assertRaises(ValueError,assess,identity,bad)
        for field in FIELDS:
            self.assertRaises(ValueError,assess,{**identity,field:'c'*len(identity[field])},records)
