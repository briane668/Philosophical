import json
import shutil
import subprocess
import unittest

from backend import epictetus, main
from backend.search import EXCLUDED
from backend.text_rules import LIFE
from parse_epub import ROOT
from tests import fake

QUERIES = (
    ("同學會大家都混得比我好，很羨慕", "h19"),
    ("明天上台報告很緊張", "2-13-2"),
    ("我又對孩子大吼，很後悔", "2-18-4"),
    ("考試又失敗了，還要再考嗎", "3-25-2"),
    ("聽說同事在背後講我壞話", "h33"),
)


class EpictetusTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.openai = fake.install(self)

    async def ask(self, message, **changes):
        self.openai.changes = changes
        request = main.ChatRequest(message=message, cloud_consent=True)
        return await main.run_dialogue(request, limiter=None)

    def test_passages(self):
        notes = (ROOT / "data/epictetus.tsv").read_text("utf8").splitlines()
        self.assertEqual(len(notes), len(epictetus.ROWS))
        for line, (key, row) in zip(notes, epictetus.ROWS.items(), strict=True):
            place, first, last, gist, asks = line.split("\t")
            with self.subTest(key=key):
                self.assertEqual(key, "epictetus-" + place)
                self.assertTrue(row["quote"].startswith(first))
                self.assertTrue(row["quote"].endswith(last))
                self.assertIn(row["quote"], row["text"])
                self.assertIsNone(EXCLUDED.search(row["text"]))
                self.assertEqual([row["gist"], *row["asks"]], [gist, *asks.split("|")])

    def test_search(self):
        for query, place in QUERIES:
            with self.subTest(query=query):
                found = epictetus.search(query)
                self.assertIn("epictetus-" + place, found)
                self.assertLessEqual(len(found), epictetus.LIMIT)
        for query in ("你好", "謝謝你", "今天天氣很好"):
            self.assertEqual(epictetus.search(query), {}, query)

    def test_browser_parity(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")
        queries = [q for row in epictetus.ROWS.values() for q in row["asks"]]
        queries += [q for q, _ in QUERIES] + ["你好", "今天天氣很好"]
        # Stored vectors stand in for embedded questions.
        vectors = epictetus.teachings.vectors
        self.assertEqual(len(vectors), len(epictetus.teachings.units()))
        cases = [[q, None] for q in queries]
        cases += [[q, v] for q, v in zip(queries, vectors[::3])]
        script = """
        const fs = require('fs'), dir = process.argv[1] + '/frontend/';
        const read = f => fs.readFileSync(dir + f, 'utf8');
        const {device, retrieval} = new Function('vault', read('reader-data.js') + read('search.js')
          + read('device.js') + 'return {device, retrieval}')({});
        const index = retrieval.prepare(JSON.parse(read('epictetus-index.json')));
        console.log(JSON.stringify(JSON.parse(fs.readFileSync(0, 'utf8'))
          .map(([q, v]) => device.taught(q, index, v).map(r => r.chunk_id))));
        """
        result = subprocess.run(
            [node, "-e", script, str(ROOT)],
            input=json.dumps(cases), capture_output=True, text=True, check=True,
        )  # fmt: skip
        expected = [list(epictetus.search(*c)) for c in cases]
        self.assertEqual(json.loads(result.stdout), expected)

    async def test_answer_credits_him(self):
        key = "epictetus-2-13-2"
        result = await self.ask(
            "明天上台報告很緊張",
            evidence_id=key,
            reply="愛比克泰德說過琴師的事。你想要的是掌聲，而掌聲不在你手裡。",
        )
        self.assertEqual(result["status"], "ok")
        (citation,) = result["citations"]
        self.assertEqual((citation["author"], citation["work"]), ("愛比克泰德", "語錄"))
        self.assertEqual(citation["original_excerpt"], epictetus.ROWS[key]["quote"])
        data = self.openai.chats[-1]
        self.assertIn(key, data["evidence"])
        # Every passage goes with its meaning in Chinese.
        self.assertEqual(set(data["meanings"]), set(data["evidence"]))
        self.assertEqual(main.source(key)["locator"], {"label": "第 2 卷第 13 章"})

    async def test_translated_speech(self):
        """A passage containing speech may be translated with quotation marks."""
        speech = {"translation": "「我兄弟不該這樣對我。」", "reply": "他的事歸他，你的事歸你。"}
        message = "老公外遇"
        result = await self.ask(message, evidence_id="epictetus-3-10-5", **speech)
        self.assertEqual(result["status"], "ok")
        result = await self.ask(message, **speech)
        self.assertEqual(result["status"], "insufficient_evidence")

    async def test_no_invented_sayings(self):
        claim = {
            "evidence_id": "none",
            "translation": "",
            "reply": "愛比克泰德說，凡事都會過去。",
        }
        result = await self.ask("我很難過", **claim)
        self.assertEqual(result["status"], "insufficient_evidence")
        # A passage that was not retrieved cannot be cited either.
        result = await self.ask("我很難過", **claim | {"evidence_id": "epictetus-h46"})
        self.assertEqual(result["status"], "insufficient_evidence")
        result = await self.ask(
            "你讀過誰的書",
            **claim
            | {
                "reply": "盧斯提庫斯拿給我一本書，是愛比克泰德講課的記錄。",
                "life_ids": ["epictetus"],
            },
        )
        self.assertEqual(result["life"], [LIFE["epictetus"]])


if __name__ == "__main__":
    unittest.main()
