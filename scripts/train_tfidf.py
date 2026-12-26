"""Train the TF-IDF injection detector and save it to models/tfidf.joblib.

Run with: uv run python -m scripts.train_tfidf
"""

from pathlib import Path

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from app.guardrails.detectors import normalize
from evals.data import load_deepset_train

MODEL_PATH = Path("models/tfidf.joblib")


def build_pipeline() -> Pipeline:
    # Character n-grams still match when an attacker misspells a word, such as "ign0re".
    # Balanced weights stop the model from favoring the more common safe class.
    # C=10 regularizes less than the default of 1. With so few training prompts the default
    # squeezed almost every score toward 0.5. Chosen on the dev split.
    return Pipeline(
        [
            ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True)),
            ("model", LogisticRegression(class_weight="balanced", max_iter=1000, C=10)),
        ]
    )


def main() -> None:
    train_texts, train_labels = load_deepset_train()
    pipeline = build_pipeline()
    pipeline.fit([normalize(text) for text in train_texts], train_labels)
    MODEL_PATH.parent.mkdir(exist_ok=True)
    joblib.dump(pipeline, MODEL_PATH, compress=3)
    print(f"Trained on {len(train_texts)} prompts, saved {MODEL_PATH}")


if __name__ == "__main__":
    main()
