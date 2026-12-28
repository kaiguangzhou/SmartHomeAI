"""Small, offline Vietnamese intent classifier trained on grouped utterances."""
from __future__ import annotations

import json
import re
from time import perf_counter
from pathlib import Path

from joblib import load


ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "assistant_nlp.joblib"


class AssistantNLP:
    """Lazily loaded TF-IDF character n-gram model with allowlisted entities."""

    def __init__(self, model_path: Path = MODEL_PATH):
        self.model_path = Path(model_path)
        self.model = None

    def _load(self):
        if self.model is None:
            if not self.model_path.is_file():
                return False
            self.model = load(self.model_path)
        return True

    @staticmethod
    def entities(text: str) -> dict:
        from core.pixel_room import normalize

        words = normalize(text)
        aliases = {
            "fan": ("fan", "quat"),
            "ac": ("ac", "air conditioner", "may lanh", "dieu hoa", "dieu hoa nhiet do", "dh", "ml"),
            "light": ("light", "lamp", "den"),
            "window": ("window", "cua so"),
        }
        devices = [device for device, names in aliases.items()
                   if any(re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", words) for name in names)]
        from core.scenes import NAMES
        scenes = [name for name in NAMES if normalize(name) in words]
        action = next((value for value, aliases_ in {
            "on": ("bat", "mo", "open", "on", "turn on", "switch on"),
            "off": ("tat", "dong", "close", "off", "turn off", "switch off"),
        }.items() if any(re.search(r"\b" + re.escape(term) + r"\b", words)
                         for term in aliases_)), None)
        clock = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", words)
        duration = re.search(r"\b(\d{1,4})\s*(phut|gio|minute|minutes|hour|hours)\b", words)
        threshold = re.search(r"\b(\d{1,2}(?:\.\d+)?)\s*(?:do|c|°c)?\b", words)
        city = None
        from core.climate import CITIES, CITY_NAMES_VI
        for index, ((name, *_), localized) in enumerate(zip(CITIES, CITY_NAMES_VI)):
            names = [normalize(name), normalize(localized)]
            if index == 0:
                names += ["ho chi minh", "sai gon", "tphcm", "hcm"]
            if any(re.search(r"\b" + re.escape(alias) + r"\b", words) for alias in names):
                city = name
                break
        return {
            "devices": devices,
            "action": action,
            "scenes": scenes,
            "time": clock.group(0) if clock else None,
            "duration": {"value": int(duration.group(1)), "unit": duration.group(2)}
                        if duration else None,
            "threshold": float(threshold.group(1)) if threshold else None,
            "city": city,
            "negated": bool(
                re.search(r"\b(đừng|không|chưa|never|don't|do not|not|without)\b",
                          text.casefold())
                or re.search(r"\b(khong|ko|chua|never|don.t|do not|not|without)\b", words)
                or re.search(r"\bdung\s+(?:bat|tat|mo|dong|chuyen|doi|dat|luu|kich hoat)\b", words)),
        }

    def predict(self, text: str) -> dict:
        if not self._load():
            return {"intent": "out_of_scope", "confidence": 0.0,
                    "entities": self.entities(text)}
        probabilities = self.model.predict_proba([text])[0]
        index = int(probabilities.argmax())
        confidence = float(probabilities[index])
        intent = str(self.model.classes_[index])
        return {
            "intent": intent if confidence >= 0.34 else "out_of_scope",
            "confidence": confidence,
            "entities": self.entities(text),
        }


def make_pipeline():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline

    return Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(2, 5),
                                  min_df=1, sublinear_tf=True, max_features=50000)),
        ("intent", LogisticRegression(C=4.0, max_iter=1500, class_weight="balanced",
                                      random_state=42)),
    ])


def train_and_evaluate(dataset_path: Path, output_dir: Path) -> dict:
    from sklearn.metrics import (accuracy_score, classification_report,
                                 confusion_matrix, f1_score)

    records = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    # A whole paraphrase family belongs to one partition. Close variants never
    # straddle train, validation and held-out test.
    split = {"train": [], "validation": [], "test": []}
    for row in records:
        partition = ("train" if row["group_index"] < 8 else
                     "validation" if row["group_index"] < 10 else "test")
        split[partition].append(row)
    model = make_pipeline()
    model.fit([r["text"] for r in split["train"]],
              [r["intent"] for r in split["train"]])
    labels = sorted(model.classes_.tolist())
    predictions = model.predict([r["text"] for r in split["test"]])
    truth = [r["intent"] for r in split["test"]]
    report = {
        "examples": {name: len(rows) for name, rows in split.items()},
        "group_split": "0-7 train, 8-9 validation, 10-11 held-out test",
        "test_accuracy": float(accuracy_score(truth, predictions)),
        "test_macro_f1": float(f1_score(truth, predictions, average="macro")),
        "classification": classification_report(
            truth, predictions, labels=labels, output_dict=True, zero_division=0),
        "labels": labels,
        "confusion_matrix": confusion_matrix(truth, predictions, labels=labels).tolist(),
        "validation_accuracy": float(accuracy_score(
            [r["intent"] for r in split["validation"]],
            model.predict([r["text"] for r in split["validation"]]))),
    }
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    from joblib import dump
    dump(model, output_dir / "assistant_nlp.joblib", compress=3)
    extractor = AssistantNLP(output_dir / "assistant_nlp.joblib")
    extractor.model = model
    from core.climate import CITIES
    entity_cases = [
        ("turn on fan", {"devices": ["fan"], "action": "on"}),
        ("close window at 21:00", {"devices": ["window"], "action": "off", "time": "21:00"}),
        ("remind me in 5 minutes", {"duration": {"value": 5, "unit": "minutes"}}),
        ("do not turn off fan", {"devices": ["fan"], "action": "off", "negated": True}),
        (f"weather {CITIES[0][0]}", {"city": CITIES[0][0]}),
    ]
    entity_checks = [
        all(extractor.entities(text).get(key) == expected
            for key, expected in wanted.items())
        for text, wanted in entity_cases
    ]
    timed_texts = [row["text"] for row in split["test"][:50]]
    started = perf_counter()
    for index in range(100):
        extractor.predict(timed_texts[index % len(timed_texts)])
    latency_ms = (perf_counter() - started) * 10
    (output_dir / "assistant_nlp_metrics.json").write_text(
        json.dumps({
            **report,
            "entity_cases": len(entity_cases),
            "entity_exact_accuracy": sum(entity_checks) / len(entity_checks),
            "mean_inference_ms": latency_ms,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    report["entity_cases"] = len(entity_cases)
    report["entity_exact_accuracy"] = sum(entity_checks) / len(entity_checks)
    report["mean_inference_ms"] = latency_ms
    return report
