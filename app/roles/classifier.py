"""Complaint category classifier: character n-gram TF-IDF + logistic regression.

Trained at start-up from ml/report_train.csv (deterministic, a few hundred milliseconds,
no pickle files). A keyword fallback is used if training is not possible.
"""

import csv
import re
import unicodedata
from functools import lru_cache

from ..config import ML_DIR
from ..util import log_event

LABELS = ("no_water", "low_pressure", "visible_leak", "other")
MIN_PROBABILITY = 0.35

KEYWORDS = {
    "visible_leak": ("leak", "burst", "লিক", "ফেটে", "pipe phete"),
    "no_water": ("no water", "dry", "পানি নেই", "পানি আসে না", "pani nai", "pani nei"),
    "low_pressure": ("low pressure", "trickle", "চাপ", "pani kom", "pressure kom"),
}


def normalise(text: str) -> str:
    """NFC, lower case, drop chandrabindu and punctuation. Keeps Bangla vowel signs."""
    value = unicodedata.normalize("NFC", text or "").lower().replace("ঁ", "")
    value = value.replace("‌", "").replace("‍", "")
    value = re.sub(r"[^\w\sঀ-৿]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def keyword_category(text: str) -> str:
    value = normalise(text)
    for label, words in KEYWORDS.items():
        if any(normalise(w) in value for w in words):
            return label
    return "other"


def load_labelled(path) -> tuple[list[str], list[str]]:
    with open(path, encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return [r["text"] for r in rows], [r["label"] for r in rows]


def build_model(texts: list[str], labels: list[str]):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    model = make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), preprocessor=normalise, sublinear_tf=True),
        LogisticRegression(C=10.0, max_iter=2000, class_weight="balanced", random_state=0),
    )
    return model.fit(texts, labels)


@lru_cache(maxsize=1)
def get_model():
    try:
        texts, labels = load_labelled(ML_DIR / "report_train.csv")
        model = build_model(texts, labels)
        log_event("classifier_trained", examples=len(texts))
        return model
    except (OSError, ImportError, ValueError, KeyError) as error:
        log_event("classifier_unavailable", level="error", error=str(error))
        return None


def classify(text: str) -> dict:
    model = get_model()
    if model is None:
        return {"category": keyword_category(text), "probability": None, "method": "keyword_fallback"}
    probabilities = model.predict_proba([text])[0]
    best = probabilities.argmax()
    category, probability = str(model.classes_[best]), float(probabilities[best])
    if probability < MIN_PROBABILITY:
        return {"category": keyword_category(text), "probability": round(probability, 2), "method": "keyword_low_confidence"}
    return {"category": category, "probability": round(probability, 2), "method": "tfidf_logreg"}
