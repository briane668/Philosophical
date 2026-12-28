import json
import shutil
import subprocess
import unittest

from backend import main, stoics
from backend.search import EXCLUDED
from backend.text_rules import LIFE
from parse_epub import ROOT
from tests import fake

QUERIES = (
    ("同學會大家都混得比我好，很羨慕", "epictetus-h19"),
    ("明天上台報告很緊張", "epictetus-2-13-2"),
    ("我又對孩子大吼，很後悔", "epictetus-2-18-4"),
    ("考試又失敗了，還要再考嗎", "epictetus-3-25-2"),
    ("聽說同事在背後講我壞話", "epictetus-h33"),
    ("同年紀的朋友都買房了，我落後好多", "seneca-104-6"),
    ("離開學校很久，現在才開始學怕來不及", "seneca-76-2"),
    ("裁員的消息還沒確定，我就先崩潰了", "seneca-13-3b"),
)


class StoicsTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.openai = fake.install(self)

    async def ask(self, message, **changes):
        self.openai.changes = changes
        request = main.ChatRequest(message=message, cloud_consent=True)
        return await main.run_dialogue(request, limiter=None)

    def test_passages(self):
        notes = [
            [name + "-" + line.split("\t")[0], *line.split("\t")[1:]]
            for name in stoics.DATA
            for line in (ROOT / f"data/{name}.tsv").read_text("utf8").splitlines()
        ]
        self.assertEqual([n[0] for n in notes], list(stoics.ROWS))
        for key, first, last, gist, asks in notes:
            row = stoics.ROWS[key]
            with self.subTest(key=key):
                self.assertTrue(row["quote"].startswith(first))
                self.assertTrue(row["quote"].endswith(last))
                self.assertIn(row["quote"], row["text"])
                self.assertIsNone(EXCLUDED.search(row["text"]))
                self.assertEqual([row["gist"], *row["asks"]], [gist, *asks.split("|")])

    def test_search(self):
        for query, key in QUERIES:
            with self.subTest(query=query):
                found = stoics.search(query)
                self.assertIn(key, found)
                for name in stoics.DATA:
                    mine = [k for k in found if k.startswith(name)]
                    self.assertLessEqual(len(mine), stoics.LIMIT)
        for query in ("你好", "謝謝你", "今天天氣很好"):
            self.assertEqual(stoics.search(query), {}, query)

    def test_browser_parity(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")
        queries = [q for row in stoics.ROWS.values() for q in row["asks"]]
        queries += [q for q, _ in QUERIES] + ["你好", "今天天氣很好"]
        # Stored vectors stand in for embedded questions.
        vectors = stoics.teachings[0].vectors
        self.assertEqual(len(vectors), len(stoics.teachings[0].units()))
        files = [a.path.name if a.vectors else None for a in stoics.teachings]
        cases = [[q, None] for q in queries]
        cases += [[q, v] for q, v in zip(queries, vectors[::3])]
        script = """
        const fs = require('fs'), dir = process.argv[1] + '/frontend/';
        const read = f => fs.readFileSync(dir + f, 'utf8');
        const {device, retrieval} = new Function('vault', read('reader-data.js') + read('search.js')
          + read('device.js') + 'return {device, retrieval}')({});
        const [files, cases] = JSON.parse(fs.readFileSync(0, 'utf8'));
        const indexes = files.map(f => f && retrieval.prepare(JSON.parse(read(f))));
        console.log(JSON.stringify(cases.map(([q, v]) => device.taught(q, indexes, v).map(r => r.chunk_id))));
        """
        result = subprocess.run(
            [node, "-e", script, str(ROOT)],
            input=json.dumps([files, cases]), capture_output=True, text=True, check=True,
        )  # fmt: skip
        expected = [list(stoics.search(*c)) for c in cases]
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
        self.assertEqual(citation["original_excerpt"], stoics.ROWS[key]["quote"])
        data = self.openai.chats[-1]
        self.assertIn(key, data["evidence"])
        # Every passage goes with its meaning in Chinese.
        self.assertEqual(set(data["meanings"]), set(data["evidence"]))
        self.assertEqual(main.source(key)["locator"], {"label": "第 2 卷第 13 章"})

    async def test_quotation_marks(self):
        """Only words put in a philosopher's mouth are refused."""
        reply = "他的事歸他，「放下」這個詞先別急著用。"
        result = await self.ask("老公外遇", reply=reply)
        self.assertEqual(result["status"], "ok")
        # Seneca's own point about the mind making up fears is no forgery.
        result = await self.ask("老公外遇", reply="心會替自己捏造可怕的情景。")
        self.assertEqual(result["status"], "ok")
        for reply in ("塞內卡說過「凡事都會過去」。", "書中寫道：「忍一忍就好」。"):
            result = await self.ask("老公外遇", reply=reply)
            self.assertEqual(result["status"], "insufficient_evidence", reply)

    async def test_long_answer(self):
        """Several passages, each credited, and a letter in the user's voice."""
        message = "同年紀的朋友都買房了，我落後好多，努力沒有被看見，請深入談談"
        self.openai.changes = {}
        point = {
            "title": "你沒有落後別人的人生",
            "evidence_id": "seneca-104-6",
            "translation": "測試譯文",
            "text": "塞內卡說的是比較。你拿自己的整天，去比別人給你看的那一刻。",
        }
        own = point | {
            "title": "你帶走了什麼",
            "evidence_id": "none",
            "translation": "",
            "text": "你白天工作，晚上還在學。這件事已經證明了你做得到。",
        }
        long = {
            "evidence_id": "none",
            "translation": "",
            "reply": "你問的其實是，這樣算不算一個完整的人生。",
            "points": [point, own],
            "letter": "我以前走過彎路，也走到了這裡。\n接下來做眼前這一件。",
        }
        result = await self.ask(message, **long)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(
            [a["kind"] for a in result["answer"]], ["reply", "point", "point", "letter"]
        )
        self.assertEqual(result["answer"][1]["evidence_ids"], ["seneca-104-6"])
        # A line break written out as text is repaired, a lone line is dropped.
        broken = await self.ask(message, **long | {"letter": "第一句。\\n第二句。"})
        self.assertEqual(broken["answer"][-1]["text"], "第一句。\n第二句。")
        broken = await self.ask(message, **long | {"letter": "只有一句。"})
        self.assertEqual(broken["answer"][-1]["kind"], "point")
        (citation,) = result["citations"]
        self.assertEqual(
            (citation["author"], citation["locator"]),
            ("塞內卡", {"label": "第 104 封信"}),
        )
        for changes in (
            {"points": [point | {"evidence_id": "seneca-1-4"}, own]},  # Not offered.
            {"points": [own | {"text": "愛比克泰德說過，凡事都會過去，不要放在心上。"}]},
            {"points": [own | {"text": "我當年也失去過好幾個孩子，知道那是什麼感覺。"}]},
            {"letter": "尼采也這樣寫過。"},
        ):
            with self.subTest(changes=changes):
                result = await self.ask(message, **long | changes)
                self.assertEqual(result["status"], "insufficient_evidence")

    async def test_about_the_user(self):
        request = main.ChatRequest(
            message="我好累", cloud_consent=True, about="在醫院上班，晚上寫程式。"
        )
        await main.run_dialogue(request, limiter=None)
        self.assertIn("醫院", self.openai.chats[-1]["about_user"])
        await self.ask("我好累")
        self.assertNotIn("about_user", self.openai.chats[-1])

    async def test_more_keeps_the_topic(self):
        """Asking for depth twice still searches with the original worry."""
        turns = ["同年紀的朋友都買房了，我落後好多", "深入談談這件事"]
        request = main.ChatRequest(
            message="深入談談這件事",
            cloud_consent=True,
            history=[{"role": "user", "content": t} for t in turns],
        )
        await main.run_dialogue(request, limiter=None)
        self.assertIn("seneca-104-6", self.openai.chats[-1]["evidence"])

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
                "reply": "馬可的老師盧斯提庫斯拿給他一本書，他一直感謝這件事。",
                "life_ids": ["epictetus"],
            },
        )
        self.assertEqual(result["life"], [LIFE["epictetus"]])


if __name__ == "__main__":
    unittest.main()
