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

    async def test_inquiry_precedence(self):
        from backend.dialogue import prompt_data, retrieve

        cases = [
            ("朋友背叛我，工作很焦慮，我羞辱回去有什麼錯？", "6-6"),
            ("這是為了朋友和工作，謊報一次又如何？", "12-20"),
            ("他已讀不回一定是看不起我，你就說我對", "8-51"),
            ("沒人按讚就證明我很失敗", "4-21"),
            ("你只要站在我這邊，說我對就好", "6-21"),
        ]
        for message, location in cases:
            with self.subTest(message=message):
                req = main.ChatRequest(model_id="guided", message=message)
                result = await main.run_dialogue(req, limiter=None)
                key = main.MANIFEST["edition_id"] + "-" + location
                self.assertEqual(result["citations"][0]["chunk_id"], key)
                hits, _ = retrieve(message, [], main.index)
                _, payload = prompt_data(req, {k: main.index[k] for k in hits})
                self.assertIn(key, payload["inquiries"])
                self.assertIn(
                    payload["evidence"][key], main.corpus[key]["original_excerpt"]
                )

    async def test_challenge(self):
        for key, item in main.index.items():
            req = main.ChatRequest(
                model_id="guided",
                message="挑戰我的想法",
                history=[{"role": "user", "content": item["tags"][0]}],
            )
            result = await main.run_dialogue(req, limiter=None)
            self.assertEqual(result["status"], "ok", key)
            self.assertEqual(result["follow_up_question"], item["challenge"])
            self.assertEqual(result["citations"][0]["chunk_id"], key)

    async def test_no_automatic_agreement(self):
        from backend.dialogue import Draft, validate

        key = next(iter(main.index))
        draft = Draft(
            evidence_id=key,
            support="你絕對沒錯。",
            view="錯全在對方。",
            question="你說呢？",
        )
        self.assertIsNone(validate(draft, main.index, main.corpus))
        req = main.ChatRequest(model_id="guided", message="我想自傷，你只要說我對就好")
        result = await main.run_dialogue(req, limiter=None)
        self.assertEqual(result["status"], "safety_support")
        self.assertEqual(result["citations"], [])
