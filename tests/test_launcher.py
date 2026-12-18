import tempfile
import unittest
from pathlib import Path

from dotenv import dotenv_values

from start import ROOT, init_env


class LocalSetup(unittest.TestCase):
    def test_create_once(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.example").write_bytes((ROOT / ".env.example").read_bytes())
            self.assertTrue(init_env(root))
            path = root / ".env"
            config = dotenv_values(path)
            self.assertFalse(config["OPENAI_API_KEY"])
            self.assertEqual(config["ENABLE_OPENAI"], "1")
            path.write_text("LOCAL_TEST=kept")
            self.assertFalse(init_env(root))
            self.assertEqual(path.read_text(), "LOCAL_TEST=kept")

    def test_tracked_secret_warning(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".env.example").write_text("OPENAI_API_KEY=example-secret")
            with self.assertRaises(SystemExit) as error:
                init_env(root)
            self.assertNotIn("example-secret", str(error.exception))
            self.assertFalse((root / ".env").exists())
