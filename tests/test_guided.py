import unittest

from backend import main
from export_reader import render
from parse_epub import ROOT


class GuidedTests(unittest.IsolatedAsyncioTestCase):
    def test_reader_up_to_date(self):
        self.assertEqual(render(), (ROOT / "frontend/reader-data.js").read_text("utf8"))

    async def test_followups(self):
        for key, item in main.index.items():
            for message, mode in [
                ("能舉例嗎？", "example"),
                ("我不同意", "objection"),
                ("我想試試小練習", "exercise"),
            ]:
                with self.subTest(key=key, mode=mode):
                    request = main.ChatRequest(
                        model_id="guided",
                        message=message,
                        history=[{"role": "user", "content": item["tags"][0]}],
                    )
                    result = await main.run_dialogue(request, limiter=None)
                    self.assertEqual(result["status"], "ok")
                    self.assertEqual(result["citations"][0]["chunk_id"], key)
                    self.assertEqual(
                        result["answer"][1]["text"], item["practice"][mode]
                    )

    async def test_no_context(self):
        request = main.ChatRequest(model_id="guided", message="我不同意")
        result = await main.run_dialogue(request, limiter=None)
        self.assertEqual(result["status"], "insufficient_evidence")
