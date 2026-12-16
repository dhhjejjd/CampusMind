import unittest
from lab.value251 import analyze,template,strict


class ValueTest(unittest.TestCase):
    def setUp(self):
        self.data=template()
        self.data.update(kind='SYNTHETIC',authorized=True,closed=True,reviewed=True,protocol_sha256='a'*64)
        for row in self.data['arms'].values():
            row.update(dict.fromkeys(row,0))
            row.update(assigned=30,scheduled=25,attended=20,helped=15,lost=5,withdrawn=5,
                       elapsed_seconds=500,total_cents=3000,assistant_minutes=60)
        self.row=self.data['arms']['campus']

    def test_denominators(self):
        self.assertEqual(analyze(template()),{'status':'NO_DATA'})
        r=analyze(self.data)
        self.assertEqual(r['status'],'SYNTHETIC')
        self.assertEqual(r['arms']['campus']['cny_per_help'],2)
        self.assertEqual(r['arms']['campus']['mean_seconds_to_schedule'],20)
        self.assertEqual(r['arms']['campus']['effective_rate'],.5)
        self.row.update(helped=0)
        self.assertIsNone(analyze(self.data)['arms']['campus']['cny_per_help'])

    def test_stop_or_hide(self):
        self.row.update(helped=19)
        self.assertEqual(analyze(self.data),dict(status='SUPPRESSED'))
        self.row.update(duplicate=1)
        self.assertEqual(analyze(self.data),dict(status='STOP'))

    def test_reject(self):
        for bad in [dict(attended=31),dict(lost=-1),dict(duplicate=False),dict(uid='x')]:
            before=dict(self.row)
            self.row.update(bad)
            self.assertRaises(ValueError,analyze,self.data)
            self.row.clear()
            self.row.update(before)
        self.data['authorized']=False
        self.assertRaises(ValueError,analyze,self.data)
        self.assertRaises(ValueError,strict,[('arms',1),('arms',2)])
