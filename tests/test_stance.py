import json
import unittest
from unittest.mock import patch

from backend import dialogue, main
from parse_epub import ROOT

CASES = json.loads((ROOT / "eval/stance.json").read_text("utf8"))


class StanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_shared_cases(self):
        for case in CASES:
            with self.subTest(**case):
                request = main.ChatRequest(
                    model_id="guided",
                    message=case["message"],
                    history=[
                        {"role": "user", "content": t} for t in case.get("history", [])
                    ],
                )
                result = await main.run_dialogue(request, limiter=None)
                self.assertEqual(result["status"], case["status"])
                text = "".join(a["text"] for a in result["answer"])
                if "passage" in case:
                    (citation,) = result["citations"]
                    self.assertTrue(
                        citation["chunk_id"].endswith("-" + case["passage"])
                    )
                else:
                    self.assertEqual(result["citations"], [])
                self.assertIn(case.get("includes", ""), text)
                if "excludes" in case:
                    self.assertNotIn(case["excludes"], text)

    async def test_core_fallback_only_when_generating(self):
        seen = []

        class Engine:
            async def generate(self, request, evidence, follow):
                seen.append(list(evidence))
                return dialogue.Draft(
                    evidence_id=next(iter(evidence)),
                    support="聽見了。",
                    view="INSUFFICIENT",
                    question="然後呢？",
                )

        # Shares no word with any passage note, so nothing is retrieved.
        request = main.ChatRequest(message="高鐵末班車幾點")
        with patch.object(main, "resolve", return_value=Engine()):
            result = await main.run_dialogue(request, limiter=None)
        self.assertEqual(len(seen[0]), 3)
        self.assertEqual(result["status"], "insufficient_evidence")
        request = main.ChatRequest(message="我該搬去台中嗎", model_id="guided")
        result = await main.run_dialogue(request, limiter=None)
        self.assertEqual(result["status"], "insufficient_evidence")
