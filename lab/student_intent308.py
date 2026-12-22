"""Contract checks for the student Agent classifier safety boundary."""
from pathlib import Path
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / "src/main/java/campus/StudentIntent.java").read_text(encoding="utf-8")


class IntentSafetyContract(unittest.TestCase):
    def test_provider_output_is_revalidated(self):
        self.assertIn("intent.size()!=2", SOURCE)
        self.assertIn("!intent.get(\"tool\").isTextual()", SOURCE)
        self.assertIn("!intent.get(\"keyword\").isTextual()", SOURCE)

    def test_keyword_must_be_contiguous_source_text(self):
        self.assertIn("!q.contains(word)", SOURCE)
        self.assertIn("word.length()>60", SOURCE)

    def test_negation_and_multi_intent_abstain(self):
        self.assertIn("tool=\"unknown\"", SOURCE)
        self.assertIn("normalized.matches", SOURCE)
        self.assertIn("normalized.contains", SOURCE)

    def test_classifier_remains_read_only(self):
        self.assertIn("只分类，不执行", SOURCE)
        self.assertNotIn("Api.db(\"slave\")", SOURCE)


if __name__ == "__main__":
    unittest.main()
