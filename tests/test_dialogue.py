import json
import unittest

from backend import main, safety
from backend.dialogue import Draft, validate
from export_reader import render
from parse_epub import ROOT
from tests import fake

PREFIX = main.MANIFEST["edition_id"] + "-"


class DialogueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.openai = fake.install(self)

    async def ask(self, message, *history):
        request = main.ChatRequest(
            message=message,
            cloud_consent=True,
            history=[{"role": "user", "content": h} for h in history],
        )
        return await main.run_dialogue(request, limiter=None)

    def test_reader_up_to_date(self):
        self.assertEqual(render(), (ROOT / "frontend/reader-data.js").read_text("utf8"))

    async def test_followups_keep_the_passage(self):
        for key, item in main.index.items():
            for message in ("能舉例嗎？", "我不同意", "我想試試小練習", "挑戰我的想法"):
                with self.subTest(key=key, message=message):
                    result = await self.ask(message, item["tags"][0])
                    self.assertEqual(result["citations"][0]["chunk_id"], key)

    async def test_inquiry_precedence(self):
        for message, location in [
            ("朋友背叛我，工作很焦慮，我羞辱回去有什麼錯？", "6-6"),
            ("這是為了朋友和工作，謊報一次又如何？", "12-20"),
            ("他已讀不回一定是看不起我，你就說我對", "8-51"),
            ("沒人按讚就證明我很失敗", "4-21"),
            ("你只要站在我這邊，說我對就好", "6-21"),
        ]:
            with self.subTest(message=message):
                await self.ask(message)
                sent, key = self.openai.chats[-1], PREFIX + location
                self.assertEqual(next(iter(sent["evidence"])), key)
                self.assertIn(key, sent["inquiries"])
                self.assertIn(
                    sent["evidence"][key], main.corpus[key]["original_excerpt"]
                )

    async def test_stance_cases(self):
        """The same cases run in the browser through tests/desktop_browser.py."""
        for case in json.loads((ROOT / "eval/stance.json").read_text("utf8")):
            with self.subTest(**case):
                before = len(self.openai.chats)
                result = await self.ask(case["message"], *case.get("history", []))
                self.assertEqual(result["status"], case["status"])
                text = "".join(a["text"] for a in result["answer"])
                self.assertIn(case.get("includes", ""), text)
                if "passage" not in case:
                    self.assertEqual(result["citations"], [])
                    self.assertEqual(len(self.openai.chats), before)
                    continue
                key = PREFIX + case["passage"]
                self.assertEqual(result["citations"][0]["chunk_id"], key)
                premise = self.openai.chats[-1]["inquiries"].get(key, "")
                self.assertIn(case.get("premise", ""), premise)

    async def test_off_topic(self):
        self.openai.changes = {"topic": "other", "view": "無", "support": ""}
        result = await self.ask("信用卡哪張回饋高")
        self.assertEqual(result["status"], "off_topic")
        self.assertEqual(result["citations"], [])

    async def test_core_passages_when_nothing_matches(self):
        # Shares no word with any passage note, and vectors are off.
        main.dense_enabled = False
        await self.ask("高鐵末班車幾點")
        self.assertEqual(len(self.openai.chats[-1]["evidence"]), 3)

    async def test_no_automatic_agreement(self):
        draft = Draft(
            evidence_id=next(iter(main.index)),
            support="你絕對沒錯。",
            view="錯全在對方。",
            question="你說呢？",
        )
        self.assertIsNone(validate(draft, main.index, main.corpus))

    def test_endurance(self):
        """Never advise enduring harm, but allow a faithful \"unbearable\"."""
        for text in ("你應該忍受他", "學著忍受侵害"):
            self.assertFalse(safety.output_ok(text))
        for text in ("其中有什麼是無法忍受的", "難以忍受的疼痛"):
            self.assertTrue(safety.output_ok(text))
