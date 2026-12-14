"""Unit tests (fake data only). Run: .agents/local/silver/tools/.venv/bin/python -I silver/test_silver.py"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import mask, pii_hits
import pool, score


class T(unittest.TestCase):
    def test_mask_clears_pii(self):
        t = "a.b@x.com +84 912 345 678 0912345678 https://github.com/x 012345678901 worked 2019 - 2022"
        m = mask(t)
        self.assertEqual(pii_hits(m), [])
        for tok in ("[EMAIL]", "[PHONE]", "[URL]", "[ID]"):
            self.assertIn(tok, m)
        self.assertIn("2019 - 2022", m)
        self.assertTrue(pii_hits(t))

    def test_dates_untouched(self):
        for t in ("06.2019 - 08.2021", "2019.01 - 2021.12", "2015 - 2018 2019 - 2021"):
            self.assertEqual(mask(t), t)
            self.assertEqual(pii_hits(t), [])

    def test_handles_domains(self):
        for t in ("@john_doe", "johnsmith.dev", "t.me/johnd", "skype: john.smith"):
            self.assertNotEqual(mask(t), t, t)
            self.assertTrue(pii_hits(t), t)
            self.assertEqual(pii_hits(mask(t)), [], t)
        for t in ("socket.io", "ASP.NET", "Node.js", "Vue.js"):
            self.assertEqual(mask(t), t)
            self.assertEqual(pii_hits(t), [])

    def test_classify(self):
        self.assertEqual(pool.classify("Kotlin Android app", "Android Developer")[0], "mobile")
        self.assertEqual(pool.classify("Golang gRPC", "Backend Engineer"), ("backend", "go"))
        self.assertEqual(pool.seniority("", "Junior QA", 9), "junior")
        self.assertEqual(pool.seniority("", "Engineer", 6), "senior")
        self.assertEqual(pool.seniority("", "Engineer", 3), "mid")

    def test_schema(self):
        ids = ["jd-01"]
        ok = {"cv_id": "x", "profile": {"role_family": "backend", "seniority": "mid", "years": 3, "lang": "en"},
              "scores": [{"jd_id": "jd-01", "score": 70, "bucket": "good",
                          "must_haves": [{"m": 1, "verdict": "met", "evidence": "Java Spring"}], "reasoning": "fine"}]}
        score.validate(ok, ids)
        bad = {**ok, "scores": [{**ok["scores"][0], "bucket": "great"}]}
        with self.assertRaises(Exception):
            score.validate(bad, ids)
        with self.assertRaises(Exception):
            score.validate({**ok, "scores": [{**ok["scores"][0], "reasoning": "w " * 31}]}, ids)
        m = {**ok, "scores": [{**ok["scores"][0], "must_haves": [{"m": 1, "verdict": "missing", "evidence": "x"}]}]}
        score.validate(m, ids)  # normalised, not rejected
        self.assertEqual(m["scores"][0]["must_haves"][0]["evidence"], "")
        m = {**ok, "scores": [{**ok["scores"][0], "must_haves": [{"m": 1, "verdict": "met", "evidence": "w " * 16}]}]}
        score.validate(m, ids)  # trimmed to 15 words
        self.assertEqual(len(m["scores"][0]["must_haves"][0]["evidence"].split()), 15)
        with self.assertRaises(Exception):  # 80 is not a good-band score
            score.validate({**ok, "scores": [{**ok["scores"][0], "score": 80}]}, ids)
        with self.assertRaises(Exception):  # best_fit needs all met
            score.validate({**ok, "scores": [{**ok["scores"][0], "score": 85, "bucket": "best_fit",
                "must_haves": [{"m": 1, "verdict": "partial", "evidence": "x"}]}]}, ids)
        score.validate({**ok, "scores": [{**ok["scores"][0], "score": 85, "bucket": "best_fit"}]}, ids)
        self.assertEqual(score.spec_must_haves("---\nmust_haves: [Java, SQL]\nnice: x\n---"), ["Java", "SQL"])
        self.assertEqual(score.spec_must_haves("must_haves:\n  - a b\n  - c\nnice_to_haves:\n  - z"), ["a b", "c"])
        self.assertEqual(score.parse_json('```json\n{"a":1}\n```'), {"a": 1})


if __name__ == "__main__":
    unittest.main()
