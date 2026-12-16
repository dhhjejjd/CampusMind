import unittest
from lab.verify250 import check


class Reconcile(unittest.TestCase):
    def test_invalid_evidence(self):
        rounds=[]
        h='f'*64
        for w in (20,50,100):
            def metrics(n):
                return dict(n=n,qps=1,p95_ms=1,p99_ms=2)
            mix={}
            for op,ratio in [('board',7),('state',1),('ack',1),('attendance/manual',1)]:
                count=w*ratio//10
                first=count//2+(count%2 if op in ('board','attendance/manual') else 0)
                mix['0/'+op+'/200']=first
                mix['1/'+op+'/200']=count-first
            rounds.append(dict(seconds=1,sampled_child_rss_mib=2,waves=1,workers=w,round=1,
                 nodes={'0':metrics(w//2),'1':metrics(w//2)},all=metrics(w),
                 codes=mix))
        data=dict(rounds=rounds,complete=True,restarted_peer_session=True,war=h)
        self.assertEqual(check(data,0,1,h),170)
        for bad in [dict(failed_http=1),dict(complete=False),dict(rounds=rounds[:-1]),dict(rounds=rounds+[rounds[0]]),
                    dict(restarted_peer_session=False),dict(war='a'*64)]:
            self.assertRaises(ValueError,check,{**data,**bad},0,1,h)
        self.assertRaises(ValueError,check,data,600,3,h)
        rounds[0]['state_retries']=3
        self.assertRaises(ValueError,check,data,0,1,h)
        rounds[0]['state_retries']=1
        rounds[0]['seconds']=float('inf')
        self.assertRaises(ValueError,check,data,0,1,h)
        for row in rounds:
            for v in [row['all'],*row['nodes'].values()]:
                v['qps']=v['n']
            row['seconds']=1
        self.assertEqual(check(data,1,1,h),170)
        rounds[0]['all']['qps']=888
        self.assertRaises(ValueError,check,data,1,1,h)
        original=rounds[0]['codes']
        rounds[0]['codes']={'0/board/200':8,'0/attendance/manual/200':2,'1/board/200':6,'1/ack/200':2,'1/state/200':2}
        self.assertRaises(ValueError,check,data,0,1,h)
        rounds[0]['codes']=original
        rounds[1]['codes']['1/ack/409']=1
        self.assertRaises(ValueError,check,data,0,1,h)
