"""Read the immutable UCI archive, account for exclusions and split by patient."""
import csv
import hashlib
import io
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.model_selection import train_test_split

from .model import AGES, FIELDS, SEXES

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "f82ac129da2ddd2299391ff6fbae3a6a58b3edcf59ac9d7bd480c00fe453112a"
SEED = 42


def describe(y, age, sex):
    """Return population counts and observed outcome prevalence, including intersections."""
    def counts(mask):
        n = int(mask.sum())
        k = int(y[mask].sum())
        return {"n": n, "positive": k, "prevalence": k / n}
    return {"all": counts(np.ones(len(y), dtype=bool)), **{
        name: {str(g): counts(groups == g) for g in np.unique(groups)}
        for name, groups in (("age", age), ("sex", sex), ("intersection", joint(age, sex)))}}


def joint(age, sex):
    return np.array([f"{a}/{s}" for a, s in zip(age, sex, strict=True)])


def load():
    path = ROOT / "data/uci-296.zip"
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Unexpected UCI archive digest")
    ids, values, targets, ages, sexes = [], [], [], [], []
    seen = set()
    flow, raw_labels, raw_sex, raw_age = (Counter() for _ in range(4))
    with zipfile.ZipFile(path) as archive, archive.open("diabetic_data.csv") as binary:
        for row in csv.DictReader(io.TextIOWrapper(binary, encoding="ascii")):
            flow["source"] += 1
            raw_labels[row["readmitted"]] += 1
            raw_sex[row["gender"]] += 1
            raw_age[row["age"]] += 1
            # The policy concerns adults discharged home, including home health / IV.
            if row["discharge_disposition_id"] not in {"1", "6", "8"}:
                flow["other_disposition"] += 1
                continue
            lower = int(row["age"].split("-")[0][1:])
            if lower < 20:
                flow["under_20"] += 1
                continue
            if row["gender"] not in SEXES:
                flow["unmapped_sex"] += 1
                continue
            if row["patient_nbr"] in seen:
                flow["repeat_eligible"] += 1
                continue
            seen.add(row["patient_nbr"])
            ids.append(row["patient_nbr"])
            values.append([int(row[f]) for f in FIELDS])
            targets.append(int(row["readmitted"] == "<30"))
            ages.append(AGES[0 if lower < 50 else 1 if lower < 70 else 2])
            sexes.append(row["gender"])
    flow["included"] = len(ids)
    meta = {"flow": flow, "source_labels": raw_labels, "source_sex": raw_sex, "source_age": raw_age}
    return tuple(map(np.array, (ids, values, targets, ages, sexes))), meta


def split(ids, y, age, sex):
    """Four disjoint patient sets, stratified on outcome and both audit attributes."""
    if len(ids) != len(set(ids)):
        raise ValueError("Repeated patient in the analytic cohort")
    strata = joint(joint(age, sex), y)
    def divide(indices, fraction):
        return train_test_split(indices, test_size=fraction, random_state=SEED,
                                stratify=strata[indices])
    rest, test = divide(np.arange(len(y)), 0.15)
    rest, selection = divide(rest, 0.10 / 0.85)
    train, calibration = divide(rest, 0.15 / 0.75)
    return dict(train=train, calibration=calibration, selection=selection, test=test)

