"""Portable inference for the discharge-time model. Only the standard library is needed."""
import math

# Each count is known by discharge. Bounds reflect the supported UCI field domain.
FIELDS = {
    "time_in_hospital": ("ימי אשפוז", 1, 14),
    "num_lab_procedures": ("בדיקות מעבדה", 0, 132),
    "num_medications": ("תרופות באשפוז", 1, 81),
    "num_procedures": ("הליכים באשפוז", 0, 6),
    "number_diagnoses": ("אבחנות מתועדות", 1, 16),
    "number_inpatient": ("אשפוזים בשנה הקודמת", 0, 21),
    "number_emergency": ("ביקורי מיון בשנה הקודמת", 0, 76),
    "number_outpatient": ("ביקורי חוץ בשנה הקודמת", 0, 42),
}
AGES = ("20–49", "50–69", "70–99")
SEXES = ("Female", "Male")


def predict(model, record):
    """Use the fitted training transform, score and frozen threshold for one record."""
    if not isinstance(record, dict) or set(record) != set(FIELDS) | {"age_group", "gender"}:
        raise ValueError("יש למלא את כל שדות הרשומה ורק אותם.")
    if record["age_group"] not in AGES or record["gender"] not in SEXES:
        raise ValueError("הקבוצה שנבחרה מחוץ לטווח העוקבה שנבדקה.")
    effects = []
    for i, (field, (label, low, high)) in enumerate(FIELDS.items()):
        value = record[field]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{label} חייב להיות מספר שלם בטווח {low}–{high}.")
        z = (math.log1p(value) - model["mean"][i]) / model["scale"][i]
        effects.append({"field": field, "label": label, "effect": z * model["coef"][i]})
    logit = model["intercept"] + sum(item["effect"] for item in effects)
    score = 1 / (1 + math.exp(-logit))
    group = record["age_group"] + "/" + record["gender"]
    threshold = model["thresholds"].get(group, model["threshold"])
    return {"score": score, "threshold": threshold, "flag": score >= threshold,
            "effects": sorted(effects, key=lambda item: -abs(item["effect"])),
            "intercept": model["intercept"], "method": model["method"]}

