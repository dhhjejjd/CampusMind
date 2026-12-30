"""Keep the agent-workflow OpenAPI contract aligned with its controller."""
from pathlib import Path
import re
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC_PATH = ROOT / "docs/openapi/agent-workflows.yaml"
CONTROLLER_PATH = ROOT / "src/main/java/campus/web/AgentWorkflowController.java"


def _load_spec():
    return yaml.safe_load(SPEC_PATH.read_text(encoding="utf-8"))


def _controller_operations():
    source = CONTROLLER_PATH.read_text(encoding="utf-8")
    base = re.search(r'@RequestMapping\("([^"]+)"\)', source).group(1)
    operations = set()
    pattern = re.compile(r'@(Get|Post)Mapping(?:\("([^"]*)"\))?')
    for verb, suffix in pattern.findall(source):
        suffix = suffix or ""
        if "{action:confirm|undo}" in suffix:
            suffixes = [suffix.replace("{action:confirm|undo}", action) for action in ("confirm", "undo")]
        else:
            suffixes = [suffix]
        for resolved in suffixes:
            operations.add((verb.lower(), base + resolved))
    return operations


def _walk_refs(node):
    if isinstance(node, dict):
        ref = node.get("$ref")
        if ref:
            yield ref
        for value in node.values():
            yield from _walk_refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk_refs(value)


def _resolve_pointer(spec, ref):
    if not ref.startswith("#/"):
        raise AssertionError(f"only local references are allowed: {ref}")
    current = spec
    for part in ref[2:].split("/"):
        current = current[part.replace("~1", "/").replace("~0", "~")]
    return current


class AgentWorkflowOpenApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = _load_spec()

    def test_operations_match_controller_routes(self):
        documented = {
            (method.lower(), path)
            for path, item in self.spec["paths"].items()
            for method in item
            if method in {"get", "post", "put", "delete", "patch"}
        }
        self.assertEqual(documented, _controller_operations())
        self.assertEqual(len(documented), 11)

    def test_all_operations_are_authenticated_and_have_unique_ids(self):
        self.assertEqual(self.spec["security"], [{"bearerAuth": []}])
        operation_ids = []
        for path, item in self.spec["paths"].items():
            for method, operation in item.items():
                if method not in {"get", "post"}:
                    continue
                operation_ids.append(operation["operationId"])
                responses = operation["responses"]
                self.assertIn("200", responses, (method, path))
                self.assertIn("401", responses, (method, path))
                self.assertIn("403", responses, (method, path))
                if "requestBody" in operation:
                    self.assertIn("400", responses, (method, path))
        self.assertEqual(len(operation_ids), len(set(operation_ids)))

    def test_local_references_resolve(self):
        refs = list(_walk_refs(self.spec))
        self.assertTrue(refs)
        for ref in refs:
            self.assertIsNotNone(_resolve_pointer(self.spec, ref), ref)

    def test_fail_closed_request_bounds_are_explicit(self):
        parse = self.spec["components"]["schemas"]["UtteranceRequest"]
        self.assertEqual(parse["additionalProperties"], False)
        self.assertEqual(parse["required"], ["utterance"])
        utterance = parse["properties"]["utterance"]
        self.assertEqual((utterance["minLength"], utterance["maxLength"]), (2, 300))

        transition = self.spec["components"]["schemas"]["TransitionRequest"]
        self.assertEqual(transition["additionalProperties"], False)
        self.assertEqual(transition["properties"]["expectedRevision"]["minimum"], 1)

        batch = self.spec["components"]["schemas"]["BatchConfirmRequest"]
        selected = batch["properties"]["selectedIds"]
        self.assertEqual((selected["minItems"], selected["maxItems"]), (1, 3))
        self.assertTrue(selected["uniqueItems"])

    def test_docs_link_to_the_machine_readable_contract(self):
        index = (ROOT / "docs/INDEX.md").read_text(encoding="utf-8")
        development = (ROOT / "docs/DEVELOPMENT-DOCUMENTATION.md").read_text(encoding="utf-8")
        self.assertIn("[OpenAPI 3.1 契约](openapi/agent-workflows.yaml)", index)
        self.assertIn("[机器可读 OpenAPI 3.1 契约](openapi/agent-workflows.yaml)", development)


if __name__ == "__main__":
    unittest.main()
