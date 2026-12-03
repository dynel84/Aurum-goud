import unittest
from datetime import datetime, timezone, timedelta
from engine import evaluate, fresh, safety, candidate

class EngineTests(unittest.TestCase):
    def test_long(self):
        r=evaluate(100,95,90,60,2,99,80,110,70,-1,-1,"Long")
        self.assertTrue(candidate(r,True,True))
        self.assertFalse(candidate(r,False,True))
        self.assertFalse(candidate(r,True,False))
    def test_short(self):
        r=evaluate(100,105,110,40,2,120,101,130,90,1,1,"Short")
        self.assertTrue(candidate(r,True,True))
    def test_missing_macro(self):
        r=evaluate(100,95,90,60,2,99,80,110,70,None,-1,"Long")
        self.assertIsNone(r["macro"])
        self.assertFalse(candidate(r,True,True))
    def test_bad_target(self):
        self.assertFalse(evaluate(100,95,90,60,2,99,80,101,70,-1,-1,"Long")["risk"])
    def test_freshness(self):
        n=datetime.now(timezone.utc)
        self.assertTrue(fresh(n,n,timedelta(hours=1)))
        self.assertFalse(fresh(n-timedelta(hours=2),n,timedelta(hours=1)))
        self.assertFalse(fresh(n+timedelta(seconds=1),n,timedelta(hours=1)))
    def test_news(self):
        n=datetime.now(timezone.utc)
        self.assertFalse(safety(n,[],None)[0])
        self.assertFalse(safety(n,[n+timedelta(minutes=30)],n+timedelta(hours=2))[0])
        self.assertTrue(safety(n,[],n+timedelta(hours=2))[0])

if __name__=="__main__":
    unittest.main()
