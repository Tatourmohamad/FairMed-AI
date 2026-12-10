"""Run with python -m fairmed.train from the project directory."""
import csv
import json
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from .data import DIGEST, ROOT, SEED, describe, joint, load, split
from .metrics import evaluate, rates
from .model import FIELDS, predict

METHODS = {
    "baseline": "קו בסיס", "over": "דגימת יתר", "under": "דגימת חסר",
    "weighted": "משקול הפסד", "post": "ספים קבוצתיים",
}
BUDGET = 0.25


def fit_rows(method, y, group):
    """Sampling is restricted to local training indices. Weighting changes the loss."""
    rng = np.random.default_rng(SEED)
    all_rows = np.arange(len(y))
    pos, neg = all_rows[y == 1], all_rows[y == 0]
    if method == "over":
        return np.r_[all_rows, rng.choice(pos, len(neg)-len(pos))], None
    if method == "under":
        return np.r_[pos, rng.choice(neg, len(pos), replace=False)], None
    if method == "weighted":
        cell = joint(group, y)
        _, inverse, counts = np.unique(cell, return_inverse=True, return_counts=True)
        weights = 1 / np.sqrt(counts[inverse])
        return all_rows, weights / weights.mean()
    return all_rows, None


def thresholds(score, y, group, equal_opportunity=False):
    """Choose the budgeted operating point on calibration patients only."""
    global_cut = float(np.quantile(score, 1-BUDGET, method="higher"))
    if not equal_opportunity:
        return global_cut, {}
    # Search common target sensitivity; ties use the same inclusive decision rule as serving.
    best = {str(g): 1.0 for g in np.unique(group)}
    for target in np.linspace(.01, .99, 99):
        cuts = {str(g): float(np.quantile(score[(group == g) & (y == 1)],
                                         1-target, method="higher")) for g in np.unique(group)}
        flagged = score >= np.array([cuts[g] for g in group])
        if flagged.mean() > BUDGET:
            break
        best = cuts
    return global_cut, best


def decisions(score, groups, policy):
    return score >= np.array([policy["thresholds"].get(g, policy["threshold"]) for g in groups])


def paired_intervals(y, baseline, winner, age, sex):
    """Paired percentile bootstrap by patient for changes in recall and worst marginal gap."""
    rng = np.random.default_rng(SEED + 1)
    diffs = []
    def values(ys, flags, a, s):
        gaps = []
        for groups in (a, s):
            recalls = [np.mean(flags[(ys == 1) & (groups == g)]) for g in np.unique(groups)]
            gaps.append(np.ptp(recalls))
        return [np.mean(flags[ys == 1]), max(gaps)]
    for _ in range(1000):
        ix = rng.integers(0, len(y), len(y))
        args = y[ix], age[ix], sex[ix]
        def get(flags):
            return values(args[0], flags[ix], args[1], args[2])
        diffs.append(np.subtract(get(winner), get(baseline)))
    return {k: np.quantile(np.array(diffs)[:, j], [.025, .975]).tolist()
            for j, k in enumerate(("recall", "gap_recall"))}


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")


def main():
    (ids, x, y, age, sex), source = load()
    parts = split(ids, y, age, sex)
    train, cal, sel, test = (parts[k] for k in ("train", "calibration", "selection", "test"))
    g = joint(age, sex)
    scale = StandardScaler().fit(np.log1p(x[train]))
    z = scale.transform(np.log1p(x))
    results = {"seed": SEED, "digest": DIGEST, **source, "cohort": describe(y, age, sex),
               "partitions": {k: describe(y[i], age[i], sex[i]) for k, i in parts.items()},
               "methods": METHODS, "selection": {}, "test": {}, "training_mix": {}}
    policies, fitted = {}, {}
    def audit(ix, score, decision):
        return evaluate(y[ix], score, decision,
                        {"age": age[ix], "sex": sex[ix], "intersection": g[ix]})

    for key in METHODS:
        if key == "post":
            estimator = fitted["baseline"]
        else:
            local, weights = fit_rows(key, y[train], g[train])
            rows = train[local]
            results["training_mix"][key] = describe(y[rows], age[rows], sex[rows])
            estimator = LogisticRegression(max_iter=500, C=1, solver="lbfgs", tol=1e-9)
            estimator.fit(z[rows], y[rows], sample_weight=weights)
        fitted[key] = estimator
        cut, cuts = thresholds(estimator.predict_proba(z[cal])[:, 1], y[cal], g[cal], key == "post")
        policy = dict(method=key, mean=scale.mean_.tolist(), scale=scale.scale_.tolist(),
                      coef=estimator.coef_[0].tolist(), intercept=float(estimator.intercept_[0]),
                      threshold=cut, thresholds=cuts, fields=list(FIELDS))
        policies[key] = policy
        score = estimator.predict_proba(z[sel])[:, 1]
        results["selection"][key] = audit(sel, score, decisions(score, g[sel], policy))

    # Freeze the deployment decision before evaluating any candidate on the holdout.
    winner = max(METHODS, key=lambda k: results["selection"][k]["utility"])
    results["winner"] = winner
    flags = {}
    for key, policy in policies.items():
        score = fitted[key].predict_proba(z[test])[:, 1]
        flags[key] = decisions(score, g[test], policy)
        results["test"][key] = audit(test, score, flags[key])
        for loc, idx in enumerate(test):
            record = dict(zip(FIELDS, map(int, x[idx])), age_group=age[idx], gender=sex[idx])
            one = predict(policy, record)
            if abs(one["score"] - score[loc]) > 1e-12 or one["flag"] != flags[key][loc]:
                raise AssertionError("Serving and experiment decisions diverged")
    results["difference_ci"] = paired_intervals(y[test], flags["baseline"], flags[winner], age[test], sex[test])
    # Use actual training examples, without patient / encounter IDs, for the demo.
    training_scores = fitted[winner].predict_proba(z[train])[:, 1]
    order = np.argsort(training_scores)
    results["examples"] = []
    for q in (.25, .95):
        i = train[order[int(q*(len(order)-1))]]
        results["examples"].append(dict(zip(FIELDS, map(int,x[i])), age_group=age[i], gender=sex[i]))
    results["policies"] = {k: {f: p[f] for f in ("threshold", "thresholds")} for k,p in policies.items()}
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    write_json(out/"experiment.json", results)
    write_json(out/"model.json", policies[winner])
    metrics = ("n","tp","fp","tn","fn","accuracy","precision","recall","f1","ap","auc","load","gap_recall","gap_fpr","utility",
               "gap_equalized_odds","gap_demographic_parity")
    with (out/"comparison.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["partition", "method", *metrics])
        for part in ("selection", "test"):
            for key, r in results[part].items():
                writer.writerow([part, key, *(r[m] for m in metrics)])
    print("Winner:", winner, "Cohort:", len(ids), "Untouched test:", len(test))
    for k,r in results["test"].items():
        print(f"{k:9} recall={r['recall']:.4f} TPR-gap={r['gap_recall']:.4f} AP={r['ap']:.4f}")


if __name__ == "__main__":
    main()
