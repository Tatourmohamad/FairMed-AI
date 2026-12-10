"""Regression checks for data boundaries, metrics, selection, serving and input validation."""
import json
import math
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np

from app import make_server
from fairmed.data import ROOT, joint, load, split
from fairmed.metrics import evaluate, rates
from fairmed.model import FIELDS, predict
from fairmed.train import fit_rows


class ExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (cls.ids, cls.x, cls.y, cls.age, cls.sex), cls.meta = load()
        cls.parts = split(cls.ids, cls.y, cls.age, cls.sex)
        cls.results = json.loads((ROOT/"results/experiment.json").read_text("utf-8"))
        cls.model = json.loads((ROOT/"results/model.json").read_text("utf-8"))

    def test_source_accounting(self):
        flow = self.meta["flow"]
        self.assertEqual(flow["source"], sum(v for k,v in flow.items() if k != "source"))
        self.assertEqual(len(set(self.ids)), len(self.y))
        self.assertEqual(self.y.sum(), self.results["cohort"]["all"]["positive"])

    def test_patient_isolation(self):
        ids = np.concatenate([self.ids[part] for part in self.parts.values()])
        self.assertEqual(len(np.unique(ids)), len(ids))
        self.assertEqual(set(ids), set(self.ids))

    def test_transform_and_features(self):
        z = np.log1p(self.x[self.parts["train"]])
        np.testing.assert_allclose(z.mean(axis=0), self.model["mean"])
        np.testing.assert_allclose(z.std(axis=0), self.model["scale"])
        self.assertEqual(self.model["fields"], list(FIELDS))
        for i, (_, low, high) in enumerate(FIELDS.values()):
            self.assertTrue(np.all((self.x[:,i] >= low) & (self.x[:,i] <= high)))

    def test_training_resamplers(self):
        part = self.parts["train"]
        y, g = self.y[part], joint(self.age[part],self.sex[part])
        for method in ("over","under"):
            rows, _ = fit_rows(method,y,g)
            self.assertTrue(np.all((rows >= 0) & (rows < len(y))))
            self.assertEqual(y[rows].sum(), len(rows)/2)
        rows, weights = fit_rows("weighted", y, g)
        self.assertAlmostEqual(weights.mean(), 1)
        self.assertEqual(len(rows), len(y))
        self.assertGreater(weights[y == 1].mean(), weights[y == 0].mean())

    def test_confusion_counts(self):
        m = rates(np.array([1,1,0,0]), np.array([True,False,False,True]))
        for k in ("tp","fn","tn","fp"):
            self.assertEqual(m[k],1)
        for k in ("recall","fpr","accuracy","precision"):
            self.assertEqual(m[k],0.5)

    def test_fairness_differences(self):
        # Each group has two events and two non-events. Equal selection rates can hide
        # unequal error rates, and a TPR-only calculation misses the second example.
        y = np.array([1, 1, 0, 0, 1, 1, 0, 0])
        groups = np.repeat(["a", "b"], 4)
        attrs = {"age": groups, "sex": groups, "intersection": groups}
        for flags, expected_eo, expected_dp in (
            ([1, 1, 0, 0, 0, 0, 1, 1], 1.0, 0.0),
            ([1, 0, 0, 0, 1, 0, 1, 1], 1.0, 0.5),
        ):
            flags = np.array(flags, dtype=bool)
            audit = evaluate(y, flags.astype(float), flags, attrs)
            for gaps in audit["gaps"].values():
                self.assertEqual(gaps["equalized_odds"], expected_eo)
                self.assertEqual(gaps["demographic_parity"], expected_dp)
            self.assertEqual(audit["gap_equalized_odds"], expected_eo)
            self.assertEqual(audit["gap_demographic_parity"], expected_dp)

    def test_selection_and_group_support(self):
        chosen = max(self.results["selection"], key=lambda k:self.results["selection"][k]["utility"])
        self.assertEqual(chosen,self.model["method"])
        for r in self.results["test"].values():
            for groups in r["groups"].values():
                self.assertEqual(sum(m["n"] for m in groups.values()),r["n"])
                self.assertTrue(all(0<m["positive"]<m["n"] for m in groups.values()))

    def test_inference_explanation_and_operating_point(self):
        for p, expected in zip(self.results["examples"], (False,True)):
            result = predict(self.model,p)
            logit = result["intercept"] + sum(f["effect"] for f in result["effects"])
            self.assertAlmostEqual(result["score"], 1/(1+math.exp(-logit)))
            self.assertEqual(result["flag"], expected)
        policy = dict(self.model, thresholds={"50–69/Male":0.0})
        self.assertTrue(predict(policy,self.results["examples"][0])["flag"])

    def test_invalid_input(self):
        record = self.results["examples"][0]
        for invalid in ({}, dict(record, gender="unknown"), dict(record, time_in_hospital=True),
                        dict(record, number_inpatient=-1), dict(record, time_in_hospital=3.5),
                        dict(record, patient_nbr=42)):
            with self.assertRaises(ValueError):
                predict(self.model, invalid)

    def test_frozen_holdout_decisions(self):
        ix = self.parts["test"]
        flags = []
        for i in ix:
            p = dict(zip(FIELDS,map(int,self.x[i])), age_group=self.age[i],gender=self.sex[i])
            flags.append(predict(self.model,p)["flag"])
        r = rates(self.y[ix],np.array(flags))
        for k,v in r.items():
            self.assertAlmostEqual(v,self.results["test"][self.model["method"]][k])


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0)
        cls.thread = threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def test_http_demo(self):
        with urlopen(self.url+"/api/experiment") as response:
            evidence = json.load(response)
        request = Request(self.url+"/api/predict",data=json.dumps(evidence["examples"][1]).encode(),
                          headers={"Content-Type":"application/json"})
        with urlopen(request) as response:
            self.assertTrue(json.load(response)["flag"])
        with urlopen(self.url+"/") as response:
            self.assertIn(b'lang="he"',response.read())

    def test_unknown_route_and_bad_json(self):
        with self.assertRaises(HTTPError) as missing:
            urlopen(self.url+"/results/model.json")
        self.assertEqual(missing.exception.code,404)
        req = Request(self.url+"/api/predict",data=b"{",headers={"Content-Type":"application/json"})
        with self.assertRaises(HTTPError) as invalid:
            urlopen(req)
        self.assertEqual(invalid.exception.code,400)


if __name__ == "__main__":
    unittest.main()
