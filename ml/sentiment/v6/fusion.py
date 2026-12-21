"""Gate features and fusion rules shared by evaluation and the saved candidate."""

import numpy as np
from scipy.special import softmax
from sklearn.dummy import DummyClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


TASKS = ("sentiment", "emergency", "valence")
EXPERTS = ("V3", "V5-C")
FEATURE_GROUPS = {
    "confidence": [
        f"{model}_{task}_{statistic}"
        for task in TASKS[:2] for model in EXPERTS for statistic in ("entropy", "margin")
    ],
    "risk_probs": [f"{model}_p_{label}" for model in EXPERTS
                   for label in ("normal", "attention", "urgent")],
    "disagreement": ["sentiment_disagree", "emergency_disagree"],
    "valence": ["V3_valence", "V5-C_valence", "valence_abs_delta"],
    "length": ["log_text_length"],
}
FEATURE_NAMES = [name for group in FEATURE_GROUPS.values() for name in group]
FN_COST = 4
RESCUE_THRESHOLDS = (0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 1.0)


def entropy(probs):
    return -(probs * np.log(probs.clip(1e-12))).sum(axis=1) / np.log(probs.shape[1])


def features(v3, v5, length):
    columns = []
    for first, second in zip(v3[:2], v5[:2], strict=True):
        for probs in (first, second):
            ordered = np.sort(probs, axis=1)
            columns.extend((entropy(probs), ordered[:, -1] - ordered[:, -2]))
    columns.extend(v3[1].T)
    columns.extend(v5[1].T)
    columns.extend(first.argmax(axis=1) != second.argmax(axis=1)
                   for first, second in zip(v3[:2], v5[:2], strict=True))
    columns.extend((v3[2], v5[2], np.abs(v3[2] - v5[2]), np.log1p(length)))
    return np.column_stack(columns)


def prepare(raw):
    experts = [tuple(softmax(raw[f"{model}_{task}"].astype(float), axis=1)
                     if task != "valence" else raw[f"{model}_{task}"].astype(float)
                     for task in TASKS) for model in EXPERTS]
    v3, v5 = experts
    return v3, v5, features(v3, v5, raw["text_length"])


def mix(v3, v5, weight):
    if v3.ndim == 2:
        weight = weight[:, None]
    return weight * v3 + (1 - weight) * v5


def fit_gate(x, v3, v5, labels, method, seed):
    if v3.ndim == 2:
        first, second = v3.argmax(axis=1) != labels, v5.argmax(axis=1) != labels
    else:
        first, second = np.abs(v3 - labels), np.abs(v5 - labels)
    informative = first != second
    winners = (first[informative] < second[informative]).astype(int)
    if not winners.size:
        return None
    if np.unique(winners).size == 1:
        classifier = DummyClassifier(strategy="most_frequent")
    elif method == "V6-C":
        classifier = MLPClassifier(hidden_layer_sizes=(16,), alpha=0.05, max_iter=400,
                                   early_stopping=True, n_iter_no_change=20, random_state=seed)
    else:
        classifier = LogisticRegression(alpha=1 / 0.3, max_iter=500, random_state=seed)
    return make_pipeline(StandardScaler(), classifier).fit(x[informative], winners)


def weight_for_v3(gate, x):
    if gate is None or 1 not in gate.classes_:
        return np.zeros(len(x))
    return gate.predict_proba(x)[:, np.flatnonzero(gate.classes_ == 1)[0]]


def urgent_cost(labels, urgent):
    truth = labels == 2
    fn = int(np.count_nonzero(truth & ~urgent))
    fp = int(np.count_nonzero(~truth & urgent))
    return FN_COST * fn + fp


def rescue_score(v3, v5, use_v3):
    urgent = v5[:, 2]
    if use_v3:
        urgent = urgent + 0.5 * np.maximum(v3[:, 2] - urgent, 0)
    return urgent


def pick_threshold(v3, v5, labels, use_v3):
    scores = rescue_score(v3, v5, use_v3)
    baseline_urgent = v5.argmax(axis=1) == 2
    return min(RESCUE_THRESHOLDS,
               key=lambda threshold: (urgent_cost(labels, baseline_urgent | (scores >= threshold)),
                                      -threshold))


def fit(method, x, v3, v5, labels, seed, *, drop_group=None, risk_gate=True,
        risk_rescue=True, rescue_v3=True):
    columns = [i for i, name in enumerate(FEATURE_NAMES)
               if name not in FEATURE_GROUPS.get(drop_group, ())]
    candidate = {"method": method, "columns": columns}
    if method in ("V6-B", "V6-C"):
        candidate["gates"] = [fit_gate(x[:, columns], a, b, y, method, seed)
                              for a, b, y in zip(v3, v5, labels, strict=True)]
    if method == "V6-D":
        candidate["gates"] = [fit_gate(x[:, columns], v3[1], v5[1], labels[1], method, seed)
                              if risk_gate else None]
        candidate["rescue_v3"] = rescue_v3
        candidate["threshold"] = (pick_threshold(v3[1], v5[1], labels[1], rescue_v3)
                                  if risk_rescue else None)
    return candidate


def predict(candidate, x, v3, v5):
    """Return two probability matrices and the valence prediction."""
    method = candidate["method"]
    x = x[:, candidate["columns"]]
    if method == "V3":
        return v3
    if method == "V5-C":
        return v5
    if method == "mean":
        return tuple((a + b) / 2 for a, b in zip(v3, v5, strict=True))
    if method in ("V6-B", "V6-C"):
        return tuple(mix(a, b, weight_for_v3(gate, x))
                     for a, b, gate in zip(v3, v5, candidate["gates"], strict=True))
    if method == "V6-A":
        # Softmax over negative normalized entropies, with temperature 0.25.
        weights = [1 / (1 + np.exp(4 * (entropy(a) - entropy(b))))
                   for a, b in zip(v3[:2], v5[:2], strict=True)]
        return tuple(mix(a, b, w) for a, b, w in
                     zip(v3, v5, (*weights, weights[0]), strict=True))
    if method != "V6-D":
        raise ValueError(f"Unknown fusion method: {method}")

    # Preserve V5-C urgent argmax and use the gate to redistribute only normal/attention.
    first, second = v3[1], v5[1]
    urgent = second.argmax(axis=1) == 2
    threshold = candidate["threshold"]
    if threshold is not None:
        urgent |= rescue_score(first, second, candidate["rescue_v3"]) >= threshold
    gate = candidate["gates"][0]
    probs = second.copy()
    if gate is not None:
        weight = weight_for_v3(gate, x)
        first_cond = first[:, :2] / first[:, :2].sum(axis=1, keepdims=True)
        second_cond = second[:, :2] / second[:, :2].sum(axis=1, keepdims=True)
        conditional = mix(first_cond, second_cond, weight)
        urgent_prob = second[:, 2].copy()
        max_conditional = conditional.max(axis=1)
        boundary = max_conditional / (1 + max_conditional)
        urgent_prob[~urgent] = np.minimum(urgent_prob[~urgent], boundary[~urgent] - 1e-9)
        probs = np.column_stack((conditional * (1 - urgent_prob[:, None]), urgent_prob))
    # For promoted rows ensure argmax expresses the risk decision, keeping nonurgent odds.
    promoted = urgent & (probs.argmax(axis=1) != 2)
    nonurgent = probs[promoted, :2]
    conditional = nonurgent / nonurgent.sum(axis=1, keepdims=True)
    probs[promoted] = np.column_stack((0.499 * conditional, np.full(len(conditional), 0.501)))
    return v5[0], probs, v5[2]
