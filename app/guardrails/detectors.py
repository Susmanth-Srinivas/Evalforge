"""Three ways to spot prompt injection, all with the same score() method."""

import re
import unicodedata
from pathlib import Path
from typing import Protocol

import joblib
import numpy as np
from huggingface_hub import hf_hub_download
from onnxruntime import InferenceSession
from tokenizers import Tokenizer

from app.guardrails.policy import ClassifierPolicy, DetectorPolicies


class InjectionDetector(Protocol):
    name: str

    def score(self, text: str) -> float:
        """Return how likely the text is an injection, from 0 to 1."""
        ...


def normalize(text: str) -> str:
    """Undo simple disguises: odd Unicode letters, invisible characters, extra spaces."""
    text = unicodedata.normalize("NFKC", text)
    visible = "".join(char for char in text if unicodedata.category(char) != "Cf")
    return " ".join(visible.split())


class KeywordDetector:
    name = "keyword"

    def __init__(self, patterns: list[str]) -> None:
        self.patterns = [re.compile(pattern, re.IGNORECASE) for pattern in patterns]

    def score(self, text: str) -> float:
        text = normalize(text)
        return 1.0 if any(pattern.search(text) for pattern in self.patterns) else 0.0


class TfidfDetector:
    """My own model, trained by scripts/train_tfidf.py."""

    name = "tfidf"

    def __init__(self, model_path: Path) -> None:
        # Loading a joblib file can run code, so only load the one from this repo.
        self.pipeline = joblib.load(model_path)

    def score(self, text: str) -> float:
        return float(self.pipeline.predict_proba([normalize(text)])[0][1])


class ClassifierDetector:
    """An open source DeBERTa model, run with ONNX Runtime so PyTorch is not needed."""

    name = "classifier"

    def __init__(self, tokenizer: Tokenizer, session: InferenceSession) -> None:
        self.tokenizer = tokenizer
        self.session = session
        # The model reads 512 tokens at most. Long text is split into overlapping windows,
        # or an attacker could hide an injection behind a long harmless start.
        self.tokenizer.enable_truncation(max_length=512, stride=64)
        self.tokenizer.no_padding()

    @classmethod
    def from_hub(cls, policy: ClassifierPolicy) -> "ClassifierDetector":
        """Download the model on first use. Later starts read it from the local cache."""
        tokenizer_path = hf_hub_download(
            policy.repo, "tokenizer.json", subfolder="onnx", revision=policy.revision
        )
        model_path = hf_hub_download(
            policy.repo, "model.onnx", subfolder="onnx", revision=policy.revision
        )
        return cls(Tokenizer.from_file(tokenizer_path), InferenceSession(model_path))

    def score(self, text: str) -> float:
        first_window = self.tokenizer.encode(text)
        windows = [first_window, *first_window.overflowing]
        return max(self.score_window(window.ids) for window in windows)

    def score_window(self, token_ids: list[int]) -> float:
        ids = np.array([token_ids], dtype=np.int64)
        inputs = {"input_ids": ids, "attention_mask": np.ones_like(ids)}
        [logits] = self.session.run(["logits"], inputs)
        # Softmax turns the two raw outputs, safe and injection, into probabilities.
        exponents = np.exp(logits[0] - logits[0].max())
        return float(exponents[1] / exponents.sum())


def build_detectors(policies: DetectorPolicies) -> list[InjectionDetector]:
    detectors: list[InjectionDetector] = []
    if policies.keyword.enabled:
        detectors.append(KeywordDetector(policies.keyword.patterns))
    if policies.tfidf.enabled:
        detectors.append(TfidfDetector(policies.tfidf.model_path))
    if policies.classifier.enabled:
        detectors.append(ClassifierDetector.from_hub(policies.classifier))
    return detectors
