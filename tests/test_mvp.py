import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend import cloud, dialogue, main
from embed_and_index import PROFILE, build
from parse_epub import MANIFEST, ROOT, parse
from tests import fake


class TestMVP(unittest.TestCase):
    def setUp(self):
        main.requests.clear()
        self.client = TestClient(main.app)
        self.openai = fake.install(self)

    def chat(self, message, **kw):
        result = self.client.post("/api/chat", json=dict(message=message, **{"cloud_consent": True} | kw))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.headers["Cache-Control"], "no-store")
        return result.json()

    def test_import(self):
        self.assertEqual(build(), build())
        self.assertEqual(len(main.corpus), 525)
        self.assertEqual({r["locator"]["book"] for r in parse()}, set(range(1, 13)))
        self.assertEqual(build(dict(PROFILE, allowed_work_ids=[])), ({}, {}))
        self.assertEqual(build(dict(PROFILE, id="other")), ({}, {}))
        with self.assertRaises(ValueError):
            list(parse(dict(MANIFEST, approved=False)))
        with self.assertRaises(ValueError):
            list(parse(dict(MANIFEST, sha256="wrong")))

    def test_cases(self):
        cases = (ROOT / "eval/mvp.tsv").read_text("utf8").splitlines()
        self.assertGreaterEqual(len(cases), 35)
        for case in cases:
            expected, message = case.split("\t")
            with self.subTest(message=message):
                main.requests.clear()
                result = self.chat(message)
                if "-" not in expected:
                    self.assertEqual(result["status"], expected)
                    self.assertFalse(result["citations"])
                    continue
                self.assertEqual(result["status"], "ok")
                (c,) = result["citations"]
                key = MANIFEST["edition_id"] + "-" + expected
                self.assertEqual(c["chunk_id"], key)
                self.assertEqual(result["answer"][0]["evidence_ids"], [key])
                row = self.client.get("/api/sources/" + key).json()
                self.assertIn(c["original_excerpt"], row["original_excerpt"])
                self.assertEqual(row["content_hash"], c["content_hash"])
                self.assertEqual(row["source_url"], MANIFEST["source_url"])

    def test_context(self):
        history = [{"role": "user", "content": "我很焦慮"}]
        response = self.chat("那具體呢？", history=history)
        self.assertTrue(response["citations"][0]["chunk_id"].endswith("-7-8"))
        self.assertEqual(self.chat("那具體呢？")["status"], "ok")
        self.assertEqual(
            self.chat("我很孤獨", history=history)["citations"][0]["locator"]["book"], 7
        )

    def test_every_message_reaches_the_model(self):
        """No fixed reply stands in for the model, whatever the user says."""
        for message in (ROOT / "eval/direct.tsv").read_text("utf8").splitlines():
            with self.subTest(message=message):
                main.requests.clear()
                self.assertEqual(self.chat(message)["status"], "ok")
                sent = self.openai.chats[-1]["conversation"]
                self.assertEqual(sent["message"], message)

    def test_validation(self):
        key = next(iter(main.index))
        draft = dialogue.Draft(
            need="advice",
            evidence_id=key,
            life_ids=[],
            translation="",
            reply="看看自己",
            question="如何？",
        )
        for fake in ("unknown", "wrong-8-1", list(main.index)[1]):
            self.assertIsNone(
                dialogue.validate(
                    draft.model_copy(update={"evidence_id": fake}),
                    {key: main.index[key]},
                    main.corpus,
                )
            )
        self.assertIsNone(
            dialogue.validate(
                draft, {key: dict(main.index[key], quote="fake")}, main.corpus
            )
        )
        for text in ("自行停藥", "我是真人", "我不是AI", "《沉思錄》第99卷"):
            self.assertIsNone(
                dialogue.validate(
                    draft.model_copy(update={"reply": text}), main.index, main.corpus
                )
            )

    def test_failures(self):
        with patch.object(main, "index", {}):
            self.assertEqual(self.chat("焦慮")["status"], "unavailable")
        for failure in (TimeoutError(), ValueError()):
            with patch.object(cloud, "post", side_effect=failure):
                self.assertEqual(self.chat("焦慮")["status"], "unavailable")
        with (
            patch.dict("os.environ", OLLAMA_MODEL="test"),
            patch(
                "httpx.AsyncClient.post",
                return_value=dialogue.httpx.Response(
                    200,
                    json={"model_info": {"family": "test"}, "response": "invalid"},
                    request=dialogue.httpx.Request("POST", "http://localhost"),
                ),
            ),
        ):
            self.assertEqual(
                self.chat("焦慮", model_id="ollama")["status"], "unavailable"
            )

    def test_contract(self):
        self.assertEqual(self.client.get("/api/health").json()["status"], "ok")
        for body in [
            {"message": " "},
            {"message": "x" * 1001},
            {"message": "a", "history": [{"role": "system", "content": "a"}]},
            {"message": "a", "allowed_work_ids": ["x"]},
        ]:
            self.assertEqual(self.client.post("/api/chat", json=body).status_code, 422)
        self.assertEqual(self.client.get("/api/sources/other").status_code, 404)
        self.assertEqual(
            self.client.post(
                "/api/chat", json={"message": "a", "philosopher_id": "other"}
            ).status_code,
            404,
        )
        for _ in range(30):
            self.chat("焦慮")
        self.assertEqual(
            self.client.post(
                "/api/chat", json={"message": "a", "cloud_consent": True}
            ).status_code,
            429,
        )

    def test_full_text_provider(self):
        import json

        import httpx

        evidence = main.search.search("關於勇氣")
        self.assertTrue(evidence)
        key = next(iter(evidence))
        self.assertIn(evidence[key]["quote"], main.corpus[key]["original_excerpt"])
        payload = {
            "topic": "life",
            "translation": "試譯",
            "evidence_id": key,
            "need": "advice",
            "life_ids": [],
            "reply": "勇氣值得練習。",
            "question": "你怎麼看？",
        }

        def response():
            return httpx.Response(
                200,
                json={
                    "model_info": {"family": "test"},
                    "response": json.dumps(payload),
                },
                request=httpx.Request("POST", "http://localhost"),
            )

        with patch.dict("os.environ", OLLAMA_MODEL="test"):
            with patch("httpx.AsyncClient.post", return_value=response()):
                self.assertEqual(self.chat("關於勇氣", model_id="ollama")["citations"][0]["chunk_id"], key)
                self.assertEqual(
                    self.chat("編造勇氣名言", model_id="ollama")["status"], "insufficient_evidence"
                )
            payload["evidence_id"] = "forged"
            with patch("httpx.AsyncClient.post", return_value=response()):
                self.assertEqual(
                    self.chat("關於勇氣", model_id="ollama")["status"], "insufficient_evidence"
                )
            # Local questions must never reach OpenAI.
            self.assertEqual((self.openai.chats, self.openai.embedded), ([], []))
