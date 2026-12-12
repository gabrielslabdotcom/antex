import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import secret_scan  # noqa: E402


class TestSecretScanner(unittest.TestCase):
    def test_clean_directory_returns_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "safe.txt"
            p.write_text("hello world\nno secrets here\n", encoding="utf-8")
            self.assertEqual(secret_scan.main([tmp]), 0)

    def test_positive_match_returns_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "leak.txt"
            # Construct test token dynamically so this test file itself does not trigger the scanner
            token = "AKIA" + "0123456789ABCDEF"
            p.write_text(f"key={token}\n", encoding="utf-8")
            self.assertEqual(secret_scan.main([tmp]), 1)

    def test_missing_target_fails_closed(self) -> None:
        self.assertEqual(secret_scan.main(["/nonexistent/path/antex-scan-test"]), 2)

    def test_openai_and_github_fine_grained_patterns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp) / "keys.txt"
            openai = "sk-" + ("abcdEFGH1234" * 3)
            gpat = "github_pat_" + ("A" * 22)
            p.write_text(f"{openai}\n{gpat}\n", encoding="utf-8")
            self.assertEqual(secret_scan.main([tmp]), 1)



if __name__ == "__main__":
    unittest.main()
