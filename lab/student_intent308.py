"""Contract checks for the student Agent classifier safety boundary."""
from pathlib import Path
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / "src/main/java/campus/agent/StudentIntent.java").read_text(encoding="utf-8")
CHAT = (Path(__file__).resolve().parents[1] / "src/main/java/campus/agent/StudentChat.java").read_text(encoding="utf-8")
CONTRACT_TEST = (Path(__file__).resolve().parents[1] / "src/test/java/campus/AgentContract319Test.java").read_text(encoding="utf-8")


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

    def test_read_plan_requires_and_canonicalizes_four_fields(self):
        self.assertIn("selected.size()!=4", CHAT)
        self.assertIn("checkedPlanNode(selected)", CHAT)
        self.assertIn("normalized.put(\"tool\"", CHAT)

    def test_batch_tasks_require_exact_unique_entries(self):
        self.assertIn("envelope.size()!=1", CHAT)
        self.assertIn("task.size()!=2", CHAT)
        self.assertIn("!seen.add(tool+day)", CHAT)

    def test_behavioral_contract_regressions_are_present(self):
        self.assertIn("class AgentContract319Test", CONTRACT_TEST)
        self.assertIn("studentIntentRejectsProtocolDrift", CONTRACT_TEST)
        self.assertIn("readPlanIsRevalidatedAndCanonicalized", CONTRACT_TEST)
        self.assertIn("batchTasksRequireExactUniqueReadOnlyEntries", CONTRACT_TEST)


if __name__ == "__main__":
    unittest.main()
