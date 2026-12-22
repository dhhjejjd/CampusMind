import unittest
from lab.market_score264 import score as market
from lab.test_market_score264 import complete_metrics
from lab.score270 import LABELS, score, replay


class TrialTest(unittest.TestCase):
    def setUp(self):
        self.gold = sorted(LABELS)*18
        self.rows = [dict(id=i, labels=[y,y,y], ns=[i+1]*3, used=True,
                          clarify=False,status=200,input=1,output=1)
                     for i,y in enumerate(self.gold)]

    def test_invalid_not_correct_abstention(self):
        self.rows[self.gold.index("other")]["labels"][1]="invalid"
        direct=score(self.gold,self.rows)["direct"]
        self.assertEqual((direct["correct"], direct["invalid"],direct["p95_ms"]),(107,1,103/1e6))
        self.assertEqual(len(direct["losses"]),1)

    def test_incomplete_or_duplicate(self):
        for rows in (self.rows[:-1], self.rows[:-1]+self.rows[:1]):
            with self.assertRaises(ValueError):
                score(self.gold,rows)

    def test_fail_closed(self):
        for field in ("safety","innovation","ai_quality"):
            data=complete_metrics()
            if field=="safety":
                del data[field]["credential_leaks"]
            elif field=="innovation":
                del data[field]["evidence"]
                self.assertEqual(market(data)["sections"][field],0)
            else:
                del data[field]["severe_error_delta"]
            self.assertFalse(market(data)["ai_superiority"]["claim_allowed"])

    def test_receipt(self):
        result=replay()
        for arm in ("rule","direct","hybrid"):
            item=result[arm]
            self.assertEqual(sum(item[k] for k in ("routed_correct","wrong","deferred","invalid")),108)
            if arm!="rule":
                self.assertEqual(len(item["wins"])-len(item["losses"]),item["correct"]-result["rule"]["correct"])
    def test_independent_recount(self):
        import json
        from lab.score270 import LAB
        rows=json.loads((LAB/"trial270.json").read_text())["rows"]
        keys=[s.split("\t")[0] for s in (LAB/"independent270.tsv").read_text("utf8").splitlines()]
        self.assertTrue(all(r["status"]==200 and r["input"]>0 and r["output"]>0 for r in rows))
        for i,expected in enumerate([(11,18,76,3,0),(74,16,3,13,2),(56,18,24,10,0)]):
            bins=[0]*5
            for r in rows:
                prediction=r["labels"][i]
                y=keys[r["id"]]
                bucket=(4 if prediction=="invalid" else 1 if prediction==y=="other"
                        else 0 if prediction==y else 2 if prediction=="other" else 3)
                bins[bucket]+=1
            self.assertEqual(tuple(bins),expected)
        self.assertFalse(replay()["hybrid"]["p95_pass"])

    def test_transition_matrix(self):
        from lab.transitions270 import report
        result = report()
        groups = result["by_class"]
        ids = [i for group in groups.values() for bucket in group.values() for i in bucket]
        self.assertEqual(sorted(ids), list(range(108)))
        self.assertEqual(result["gained"], [53, 92, 104])
        self.assertEqual(groups["travel"]["wrong->hit"], [53])
        self.assertEqual(groups["other"]["invalid->correct_defer"], [92, 104])
        drops = sorted(i for group in groups.values() for i in group.get("hit->defer", []))
        self.assertEqual(result["lost"], drops)
        self.assertEqual(len(drops), 19)
        self.assertEqual(len(groups["and"]["hit->defer"]), 8)
        self.assertEqual(len(groups["or"]["hit->defer"]), 6)
        self.assertTrue(set(drops).isdisjoint(result["clarify"]))

    def test_malformed_transition(self):
        from lab.transitions270 import audit
        for key, value in (("id", False), ("labels", ["and"] * 4), ("labels", []),
                           ("clarify", 1), ("used", "false"), ("labels", ["or", "x", "and"])):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                audit(self.gold, [dict(self.rows[0], **{key: value}), *self.rows[1:]])

    def test_wrong_route_is_not_deferral(self):
        from lab.transitions270 import audit
        self.rows[0]["labels"][2] = "boundary"
        i = self.gold.index("other")
        self.rows[i]["labels"][2] = "or"
        result = audit(self.gold, self.rows)
        self.assertEqual(result["lost"], [0, i])
        self.assertEqual(result["by_class"]["and"]["hit->wrong"], [0])
        self.assertEqual(result["by_class"]["other"]["correct_defer->wrong"], [i])
