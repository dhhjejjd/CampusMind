"""All examples and error probes here are synthetic."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from audit import audit, Invalid, lines, ranked, evaluate


SAMPLE = Path(__file__).with_name('synthetic.csv')


class StudyAudit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=SAMPLE.parent)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'mutated.csv'
        self.data = lines(SAMPLE)
        self.code = self.data[1].split(',')[2]

    def write(self, records):
        self.path.write_bytes(('\ufeff'+'\r\n'.join(records)).encode())

    def test_oracle(self):
        for scene, closed, n, best in [('X',0,18,(1,4)), ('X',1,11,(1,4)),
                                       ('Y',0,20,(1,3,4)), ('Y',1,11,(1,4))]:
            choices = ranked(scene,closed)
            self.assertEqual((len(choices),choices[0][2]),(n,best))
        self.assertEqual(evaluate('X',False,[2,1])[0],'overlap_or_order')
        self.assertEqual(evaluate('Y',True,[1,3])[0],'transfer')

    def test_replay(self):
        result = audit([SAMPLE])
        cells = result['aggregate']
        self.assertEqual(cells['X']['B']['after']['unfinished'],1)
        self.assertIsNone(cells['X']['B']['recovered']['rate'])
        self.assertEqual(cells['X']['A']['maintained']['rate'],1)
        self.assertEqual(cells['Y']['B']['after']['transfer'],1)
        self.assertEqual(cells['Y']['B']['recovered']['rate'],0)
        self.assertEqual(cells['Y']['A']['recovered']['rate'],1)
        self.assertEqual(cells['Y']['seconds_median_B_minus_A'],-0.107)
        self.assertNotIn(self.code,json.dumps(result))
        self.write(self.data)
        self.assertEqual(audit([self.path]),result)

    def test_withdrawal(self):
        self.write([self.code])
        self.assertEqual(audit([SAMPLE],withdrawal=self.path),
                         dict(pairs=0,excluded_files=1,status='no_pairs',source='synthetic'))
        self.write(['bad'])
        with self.assertRaisesRegex(Invalid,'withdrawal_file'):
            audit([SAMPLE],withdrawal=self.path)

    def test_no_mixing(self):
        with self.assertRaisesRegex(Invalid,'no_files'):
            audit([])
        with self.assertRaisesRegex(Invalid,'duplicate_export'):
            audit([SAMPLE,SAMPLE])
        with self.assertRaisesRegex(Invalid,'withdrawal_file_required'):
            audit([SAMPLE],'consented')
        self.write([])
        with self.assertRaisesRegex(Invalid,'source_or_schema'):
            audit([SAMPLE],'consented',self.path)

    def test_incomplete(self):
        for data in [self.data[:-1], self.data+self.data[1:2], self.data[:1]+self.data[1:][::-1]]:
            self.write(data)
            with self.assertRaises(Invalid):
                audit([self.path])

    def test_invalid_records(self):
        for field, value in [('before','1|1'),('after','7'),('scene','Y'),('beforeWalk','0'),
                             ('maintained','0'),('seconds','1.000'),('rating','6'),('id','abc'),
                             ('affected','true'),('group','=formula'),('hints','-1'),('errors','10000'),
                             ('accept','是'),('beforePoints','1'),('afterOptimal','false')]:
            with self.subTest(field=field):
                cols = self.data[1].split(',')
                cols[self.data[0].split(',').index(field)] = value
                self.write(self.data[:1]+[','.join(cols)]+self.data[2:])
                with self.assertRaises(Invalid) as error:
                    audit([self.path])
                self.assertNotIn(self.code,str(error.exception))
                self.assertNotIn('=formula',str(error.exception))


if __name__ == '__main__':
    unittest.main()
