import unittest
from lab.verify250 import check


class Reconcile(unittest.TestCase):
    def test_invalid_evidence(self):
        rounds=[]
        h='f'*64
        for w in (20,50,100):
            def metrics(n):
                return dict(n=n,qps=1,p95_ms=1,p99_ms=2)
            rounds.append(dict(seconds=1,sampled_child_rss_mib=2,waves=1,workers=w,round=1,
                 nodes={'0':metrics(w//2),'1':metrics(w//2)},all=metrics(w),
                 codes={'0/board/200':7*w//10,'1/state/200':w//10,'1/ack/200':w//10,'1/attendance/manual/200':w//10}))
        data=dict(rounds=rounds,complete=True,restarted_peer_session=True,war=h)
        self.assertEqual(check(data,0,1,h),170)
        for bad in [dict(complete=False),dict(rounds=rounds[:-1]),dict(rounds=rounds+[rounds[0]]),
                    dict(restarted_peer_session=False),dict(war='a'*64)]:
            self.assertRaises(ValueError,check,{**data,**bad},0,1,h)
        self.assertRaises(ValueError,check,data,600,3,h)
        rounds[1]['codes']['1/ack/409']=1
        self.assertRaises(ValueError,check,data,0,1,h)
