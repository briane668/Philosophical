import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import cloud, main
from backend.search import PassageSearch
from backend.semantic import DIM, MODEL, Semantic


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


class SemanticTest(unittest.IsolatedAsyncioTestCase):
    async def test_cache_and_retrieval(self):
        items = list(main.corpus.items())[:3]
        search = PassageSearch(dict(items))

        async def embed(endpoint, body):
            self.assertEqual(endpoint, "embeddings")
            return {
                "model": MODEL,
                "data": [
                    {"index": i, "embedding": [int(i == j) for j in range(DIM)]}
                    for i in reversed(range(len(body["input"])))
                ],
            }

        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(cloud, "post", side_effect=embed) as post,
        ):
            index = Semantic(search, Path(folder) / "test.json")
            await index.build()
            await index.build()
            self.assertEqual(post.await_count, 1)
            result = await index.search("私人測試字串")
            self.assertEqual(list(result), [index.rows[0][0]])
            self.assertNotIn("私人測試字串", index.path.read_text())
            index.signature = "changed"
            with self.assertRaises(ValueError):
                index.load()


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
            self.assertEqual(summary["contract"], [52, 52])
            self.assertEqual(summary["target"], [32, 32])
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
