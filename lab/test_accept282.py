import unittest
from lab.paired281 import compare
from lab.value281 import audit
from lab.score274 import report


class Acceptance(unittest.TestCase):
    def test_receipt(self):
        r=report()
        self.assertEqual(r["change"],dict(gain=[9,29,89],loss=[]))
        self.assertEqual(r["hybrid"]["misroutes"],13)
        self.assertFalse(r["hybrid"]["speed_pass"])
        self.assertEqual(r["meter"]["ok"],100)
        self.assertEqual(audit()["usage"],[69253,43059])
        self.assertLess(audit()["peak_cny"],10)

    def test_failed_attempts_retained(self):
        a=dict(pair=1,task="booking",arm="manual",ms=100,steps=5,ok=True,errors=0,manual=False)
        b=dict(a,arm="agent",ms=130,steps=3)
        rows=[a,b,dict(a,pair=2),dict(b,pair=2,ok=False,errors=1,manual=True)]
        result=compare(rows)["booking"]
        self.assertEqual(result["median_ms_saved"],-30)
        self.assertEqual(result["failures"],[0,1])
        self.assertEqual(result["agent_handoffs"],1)
        self.assertEqual(result["joint_clean"],1)
        self.assertEqual(result["pairs"],2)
        for bad in ([],[a],[a,a],[a,dict(b,email="x")],[a,dict(b,ms=False)]):
            with self.assertRaises(ValueError):
                compare(bad)
