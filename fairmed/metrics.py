"""Operational metrics use the frozen binary decision. Ranking metrics use raw scores."""
import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def rates(y, flag):
    tp = int(np.sum((y == 1) & flag))
    fp = int(np.sum((y == 0) & flag))
    fn, tn = int(y.sum()) - tp, int((y == 0).sum()) - fp
    precision = tp / (tp + fp) if tp + fp else 0.0
    return dict(n=len(y), positive=tp+fn, tp=tp, fp=fp, fn=fn, tn=tn,
                recall=tp/(tp+fn), fpr=fp/(tn+fp), precision=precision,
                accuracy=(tp+tn)/len(y), f1=2*tp/(2*tp+fp+fn), load=(tp+fp)/len(y))


def evaluate(y, score, flag, attributes):
    result = rates(y, flag)
    result.update(ap=float(average_precision_score(y, score)), auc=float(roc_auc_score(y, score)))
    result["groups"], result["gaps"] = {}, {}
    for name, groups in attributes.items():
        rows = {str(g): rates(y[groups == g], flag[groups == g]) for g in np.unique(groups)}
        gaps = {k: max(r[k] for r in rows.values()) - min(r[k] for r in rows.values())
                for k in ("recall", "fpr", "load")}
        # Worst-case equalized odds and demographic parity differences for this grouping.
        gaps["equalized_odds"] = max(gaps["recall"], gaps["fpr"])
        gaps["demographic_parity"] = gaps["load"]
        result["groups"][name] = rows
        result["gaps"][name] = gaps
    for metric in ("recall", "fpr", "equalized_odds", "demographic_parity"):
        result["gap_" + metric] = max(result["gaps"][k][metric] for k in ("age", "sex"))
    result["utility"] = (result["recall"] - .5 * result["gap_recall"] - .25 * result["gap_fpr"]
                         - 2 * max(0, result["load"] - .25))
    return result

