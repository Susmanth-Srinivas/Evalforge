from collections import Counter

from presidio_analyzer import AnalyzerEngine
from presidio_analyzer.nlp_engine import NlpEngineProvider
from presidio_anonymizer import AnonymizerEngine

from app.guardrails.policy import PiiPolicy

# The small spaCy model is enough because the default entities are found by patterns and
# checksums. Only PERSON depends on how good the language model is.
NLP_CONFIG = {
    "nlp_engine_name": "spacy",
    "models": [{"lang_code": "en", "model_name": "en_core_web_sm"}],
}


class PiiRedactor:
    def __init__(self, policy: PiiPolicy) -> None:
        nlp_engine = NlpEngineProvider(nlp_configuration=NLP_CONFIG).create_engine()
        self.analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])
        self.anonymizer = AnonymizerEngine()
        self.policy = policy

    def redact(self, text: str) -> tuple[str, Counter[str]]:
        """Replace PII with a tag such as <EMAIL_ADDRESS>, and count what was found."""
        found = self.analyzer.analyze(
            text=text,
            language="en",
            entities=self.policy.entities,
            score_threshold=self.policy.min_score,
        )
        result = self.anonymizer.anonymize(text=text, analyzer_results=found)
        return result.text, Counter(item.entity_type for item in result.items)
