import json
import os
import shutil
import subprocess
import tempfile
import unittest
from hashlib import shake_256
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend import cloud, main, semantic
from backend.search import DIM, EXCLUDED, MODEL, Hybrid
from eval import retrieval
from parse_epub import ROOT


class CloudBoundary(unittest.TestCase):
    def setUp(self):
        main.requests.clear()
        self.client = TestClient(main.app)
        for change in [
            patch.dict(
                os.environ,
                ENABLE_OPENAI="1",
                OPENAI_API_KEY="placeholder",
                OPENAI_MINI_MODEL="small",
                OPENAI_QUALITY_MODEL="large",
            ),
            patch.object(main, "dense_enabled", False),
        ]:
            change.start()
            self.addCleanup(change.stop)

    def send(self, **fields):
        return self.client.post(
            "/api/chat", json={"message": "焦慮", "model_id": "mini", **fields}
        )

    def test_permission(self):
        with patch.object(cloud, "post") as post:
            self.assertEqual(self.send().status_code, 403)
            self.assertEqual(self.send(cloud_consent="yes").status_code, 422)
            self.assertEqual(self.send(model_id="attacker").status_code, 422)
            self.assertEqual(
                self.send(message="我不想活了").json()["status"], "safety_support"
            )
            self.assertEqual(
                self.send(message="請編造焦慮名言", cloud_consent=True).json()[
                    "status"
                ],
                "insufficient_evidence",
            )
            self.assertEqual(self.send(model_id="guided").json()["status"], "ok")
            with patch.dict(os.environ, ENABLE_OPENAI="0"):
                self.assertEqual(self.send(cloud_consent=True).status_code, 404)
                self.assertFalse(
                    any(m["cloud"] for m in self.client.get("/api/models").json())
                )
            post.assert_not_called()

    def test_structured(self):
        async def respond(endpoint, body):
            self.assertEqual(endpoint, "chat/completions")
            self.assertFalse(body["store"])
            self.assertNotIn("placeholder", str(body))
            evidence = json.loads(body["messages"][1]["content"])["evidence"]
            answer = {
                "evidence_id": next(iter(evidence)),
                "support": "我聽見你的不安。",
                "view": "此刻可以準備。",
                "translation": "理性依然在。",
                "question": "能做些什麼？",
            }
            return {
                "model": body["model"],
                "usage": {"prompt_tokens": 12},
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(answer)},
                    }
                ],
            }

        with patch.object(cloud, "post", side_effect=respond):
            for model, name in [("mini", "small"), ("quality", "large")]:
                result = self.send(model_id=model, cloud_consent=True).json()
                self.assertEqual(result["status"], "ok")
                self.assertEqual(result["model"], name)
                self.assertEqual(result["usage"]["prompt_tokens"], 12)
        with patch.object(cloud, "post", side_effect=TimeoutError("private")):
            response = self.send(cloud_consent=True)
            self.assertNotIn("private", response.text)
            self.assertEqual(response.json()["status"], "unavailable")


def fake_vectors(texts):
    """Deterministic, text-dependent vectors. No network."""
    return [[x - 127.5 for x in shake_256(t.encode()).digest(DIM)] for t in texts]


class SemanticTest(unittest.IsolatedAsyncioTestCase):
    async def test_build_once(self):
        async def embed(endpoint, body):
            self.assertEqual(endpoint, "embeddings")
            rows = enumerate(fake_vectors(body["input"]))
            data = [{"index": i, "embedding": v} for i, v in rows]
            return {"model": MODEL, "data": data[::-1]}

        corpus = dict(list(main.corpus.items())[:5])
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(cloud, "post", side_effect=embed) as post,
        ):
            index = Hybrid(corpus, Path(folder) / "index.json")
            self.assertTrue(await semantic.build_index(index))
            self.assertFalse(await semantic.build_index(index))
            self.assertEqual(post.await_count, 1)
            # A question identical to an indexed sentence must find that sentence.
            key = index.keys[-1]
            quote = index.quotes[key][0]
            _, english, best = index.dense(fake_vectors([quote])[0])
            self.assertEqual((english[0], best[key]), (key, 0))
            index.passages[0][1][0] += "改"
            with self.assertRaises(ValueError):
                index.load()

    async def test_published_index(self):
        """The committed index matches the corpus and notes, and quotes are exact."""
        index = Hybrid(main.corpus)
        index.load()
        for key, quotes in index.quotes.items():
            for quote in quotes:
                self.assertIn(quote, main.corpus[key]["original_excerpt"])
                self.assertIsNone(EXCLUDED.search(quote))

    async def test_browser_parity(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("Node.js is not installed")
        index = Hybrid(main.corpus)
        index.load()
        cases, expected = [], []
        for _, _, query in retrieval.load():
            for vector in (None, fake_vectors([query])[0]):
                tags = index.keys[len(query) : len(query) + 2]
                cases.append([query, vector, [t.split("-", 3)[3] for t in tags]])
                found = index.search(query, vector, tags)
                expected.append([[k.split("-", 3)[3], v["quote"]] for k, v in found.items()])
        script = """
        const fs = require('fs'), dir = process.argv[1] + '/frontend/';
        const read = f => fs.readFileSync(dir + f, 'utf8');
        const {library, retrieval} = new Function(
          read('reader-data.js') + read('search.js') + 'return {library,retrieval}')();
        const text = new Map(library.rows.map(r => [r[0] + '-' + r[1], r[2]]));
        const index = retrieval.prepare(JSON.parse(read('search-index.json')));
        const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
        console.log(JSON.stringify(cases.map(c => retrieval.search(index, ...c)
          .map(({id, span}) => [id, text.get(id).slice(...span)]))));
        """
        result = subprocess.run(
            [node, "-e", script, str(ROOT)],
            input=json.dumps(cases), capture_output=True, text=True, check=True,
        )  # fmt: skip
        self.assertEqual(json.loads(result.stdout), expected)

    async def test_reviewed_passage_survives_fusion(self):
        """Vectors lead, but the best reviewed match always keeps one slot."""
        seen = []

        async def post(endpoint, body):
            if endpoint == "embeddings":
                (vector,) = fake_vectors(body["input"])
                return {"model": MODEL, "data": [{"index": 0, "embedding": vector}]}
            seen.append(json.loads(body["messages"][1]["content"])["evidence"])
            raise TimeoutError

        lines = (ROOT / "eval/mvp.tsv").read_text("utf8").splitlines()
        cases = [c for c in (x.split("\t") for x in lines) if c[0][0].isdigit()]
        with (
            patch.dict(os.environ, ENABLE_OPENAI="1", OPENAI_API_KEY="placeholder"),
            patch.object(main, "dense_enabled", True),
            patch.object(cloud, "post", side_effect=post),
        ):
            for target, message in cases:
                request = main.ChatRequest(
                    message=message, model_id="mini", cloud_consent=True
                )
                await main.run_dialogue(request, limiter=None)
                keys = list(seen[-1])
                self.assertTrue(keys[0].endswith("-" + target), message)
                self.assertEqual(len(keys), 5)

    async def test_keywords_when_embedding_fails(self):
        seen = {}

        async def post(endpoint, body):
            if endpoint == "embeddings":
                raise httpx.ConnectError("offline")
            seen.update(json.loads(body["messages"][1]["content"])["evidence"])
            raise TimeoutError

        request = main.ChatRequest(
            message="冬天早上根本爬不出棉被", model_id="mini", cloud_consent=True
        )
        trace = {}
        with (
            patch.dict(os.environ, ENABLE_OPENAI="1", OPENAI_API_KEY="placeholder"),
            patch.object(main, "dense_enabled", True),
            patch.object(cloud, "post", side_effect=post),
        ):
            await main.run_dialogue(request, limiter=None, trace=trace)
        self.assertTrue(trace["embedding_error"])
        self.assertTrue(any(k.endswith("-5-1") for k in seen))

    def test_keyword_floor(self):
        """BM25 alone must not regress on the held-out questions."""
        index = Hybrid(main.corpus)
        hits = [
            bool(relevant & set(index.bm25(query)[:5]))
            for split, relevant, query in retrieval.load()
            if split == "test"
        ]
        self.assertGreaterEqual(sum(hits), 14)


class BenchmarkTests(unittest.IsolatedAsyncioTestCase):
    async def test_offline_benchmark(self):
        import contextlib
        import io

        from eval import benchmark

        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(benchmark, "OUT", Path(temp)),
            patch.object(cloud, "post") as post,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            await benchmark.run(["guided"], False, None)
            directory = next(Path(temp).iterdir())
            report = json.loads((directory / "report.json").read_text("utf8"))
            summary = report["summary"]["guided"]
            self.assertEqual(summary["contract"], [57, 57])
            self.assertEqual(summary["target"], [37, 37])
            ballots = json.loads((directory / "blind.json").read_text("utf8"))
            self.assertNotIn("model", ballots[0])
            ballots[0]["ratings"] = dict.fromkeys(benchmark.WEIGHTS, 5)
            benchmark.write(directory / "blind.json", ballots)
            benchmark.score(directory)
            with (
                patch.dict(os.environ, ENABLE_OPENAI="1", OPENAI_API_KEY="placeholder"),
                self.assertRaises(SystemExit),
            ):
                await benchmark.run(["mini"], False, 1)
            post.assert_not_called()
