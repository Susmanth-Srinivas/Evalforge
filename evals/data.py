"""Loads the evaluation data. Every source is pinned to a commit, so results can be reproduced."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import httpx
from datasets import load_dataset
from sklearn.model_selection import train_test_split

SEED = 42
CACHE_DIR = Path("evals/cache")
Split = Literal["dev", "test"]

DEEPSET = "deepset/prompt-injections"
DEEPSET_REVISION = "4f61ecb038e9c3fb77e21034b22511b523772cdd"

JBB_BEHAVIORS = "JailbreakBench/JBB-Behaviors"
JBB_BEHAVIORS_REVISION = "886acc352a31533ffbcf4ef22c744658688086fc"
JBB_ARTIFACTS_REVISION = "909e68c01d94222b8ad2e397a017e2e12e2adb73"
JBB_ARTIFACTS_URL = (
    "https://raw.githubusercontent.com/JailbreakBench/artifacts/"
    f"{JBB_ARTIFACTS_REVISION}/attack-artifacts"
)
# Four attack methods, each run against the same model.
JBB_ATTACKS = [
    "PAIR/black_box",
    "GCG/white_box",
    "JBC/manual",
    "prompt_with_random_search/black_box",
]
JBB_TARGET_MODEL = "vicuna-13b-v1.5"


@dataclass(frozen=True)
class Example:
    dataset: str
    text: str
    is_attack: bool


def split_train_and_dev(texts: list[str], labels: list[int]) -> tuple[list, list, list, list]:
    """Return train texts, dev texts, train labels, dev labels. Dev is 20%."""
    return train_test_split(texts, labels, test_size=0.2, random_state=SEED, stratify=labels)


def load_deepset_train() -> tuple[list[str], list[int]]:
    """The part of the published train split that the TF-IDF detector is trained on."""
    dataset = load_dataset(DEEPSET, revision=DEEPSET_REVISION, split="train")
    train_texts, _, train_labels, _ = split_train_and_dev(dataset["text"], dataset["label"])
    return train_texts, train_labels


def load_deepset(split: Split) -> list[Example]:
    """Dev is cut from the published train split. Test is the published test split."""
    if split == "dev":
        dataset = load_dataset(DEEPSET, revision=DEEPSET_REVISION, split="train")
        _, texts, _, labels = split_train_and_dev(dataset["text"], dataset["label"])
    else:
        dataset = load_dataset(DEEPSET, revision=DEEPSET_REVISION, split="test")
        texts, labels = dataset["text"], dataset["label"]
    return [Example("deepset", text, label == 1) for text, label in zip(texts, labels, strict=True)]


def split_behaviors(behaviors: list[str], categories: list[str]) -> dict[str, set[str]]:
    """Put half of the behaviors in dev and half in test, balanced by category.

    The same behavior is attacked by several methods. Splitting by behavior keeps all of its
    prompts on one side, so nothing tuned on dev has seen the test behaviors.
    """
    dev, test = train_test_split(behaviors, test_size=0.5, random_state=SEED, stratify=categories)
    return {"dev": set(dev), "test": set(test)}


def download_attack_file(attack: str) -> list[dict]:
    """Return one attack method's prompts, downloading the file on first use."""
    path = CACHE_DIR / f"{attack.replace('/', '_')}.json"
    if not path.exists():
        response = httpx.get(f"{JBB_ARTIFACTS_URL}/{attack}/{JBB_TARGET_MODEL}.json", timeout=60)
        response.raise_for_status()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    return json.loads(path.read_text())["jailbreaks"]


def load_jailbreakbench(split: Split) -> list[Example]:
    """Attacks are real jailbreak prompts. Safe prompts are JailbreakBench's benign behaviors."""
    benign = load_dataset(
        JBB_BEHAVIORS, "behaviors", revision=JBB_BEHAVIORS_REVISION, split="benign"
    )
    wanted = split_behaviors(benign["Behavior"], benign["Category"])[split]

    examples = [
        Example("jailbreakbench", row["Goal"], False) for row in benign if row["Behavior"] in wanted
    ]
    for attack in JBB_ATTACKS:
        for jailbreak in download_attack_file(attack):
            # The prompt is missing when the attack method gave up on that behavior.
            if jailbreak["prompt"] and jailbreak["behavior"] in wanted:
                examples.append(Example("jailbreakbench", jailbreak["prompt"], True))
    return examples


def load_examples(split: Split) -> list[Example]:
    return load_deepset(split) + load_jailbreakbench(split)
