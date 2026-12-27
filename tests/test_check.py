import io
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

import httpx

from eval import check_openai as probe


class ProbeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for change in (
            patch.dict(
                os.environ,
                ENABLE_OPENAI="1",
                OPENAI_API_KEY="private-test-value",
                OPENAI_MINI_MODEL="test-mini",
            ),
            patch.object(probe.main, "dense_enabled", False),
        ):
            change.start()
            self.addCleanup(change.stop)

    async def test_read_only(self):
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(probe.cloud, "post") as post,
            patch.object(httpx.AsyncClient, "get") as get,
        ):
            get.return_value = httpx.Response(200, json={"data": [{"id": "test-mini"}]})
            self.assertEqual(await probe.check(), 0)
            get.return_value = httpx.Response(401, text="private-test-value")
            self.assertEqual(await probe.check(), 1)
            post.assert_not_called()
        self.assertNotIn("private-test-value", output.getvalue())
        self.assertIn("401", output.getvalue())

    async def test_generation_diagnostics(self):
        output = io.StringIO()
        with (
            redirect_stdout(output),
            patch.object(
                probe.cloud, "post", side_effect=TimeoutError("private-test-value")
            ) as post,
        ):
            self.assertEqual(await probe.check(True), 1)
            post.assert_awaited_once()
        self.assertIn("generation", output.getvalue())
        self.assertIn("timeout", output.getvalue())
        self.assertNotIn("private-test-value", output.getvalue())

    async def test_unsupported_citation(self):
        from backend.dialogue import Draft

        output = io.StringIO()
        draft = Draft(
            evidence_id="fake",
            need="advice",
            life_ids=[],
            translation="",
            reply="值得停下來看看",
            question="你願意嗎？",
        )
        with (
            redirect_stdout(output),
            patch.object(probe.cloud.OpenAI, "generate", return_value=draft),
        ):
            self.assertEqual(await probe.check(True), 1)
        self.assertIn("validation", output.getvalue())

    async def test_comparison_and_abstention(self):
        from backend.dialogue import Draft

        output = io.StringIO()

        async def abstain(request, evidence):
            found = [k.split("20260521-")[1] for k in evidence if "20260521-" in k]
            self.assertEqual(found[0], "8-1")
            self.assertIn("3-4", found)
            self.assertEqual(len(found), 5)
            return Draft(
                evidence_id=next(iter(evidence)),
                need="advice",
                life_ids=[],
                translation="",
                reply="你絕對沒錯",
                question="你願意嗎？",
            )

        with (
            redirect_stdout(output),
            patch.object(probe.cloud.OpenAI, "generate", side_effect=abstain),
        ):
            self.assertEqual(await probe.check(True), 1)
        self.assertIn("OpenAI 已回覆", output.getvalue())
        self.assertIn("insufficient_evidence", output.getvalue())
