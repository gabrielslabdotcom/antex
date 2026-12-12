import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))
sys.path.insert(0, str(ROOT / "services" / "eval-runner"))

from limits import EvalLimits, EvalLimitsError  # noqa: E402
from provider_json import ProviderResponseValidationError, validate_provider_chat_response  # noqa: E402


class TestEvalLimits(unittest.TestCase):
    def test_defaults_and_env_override(self) -> None:
        lim = EvalLimits.from_env({})
        self.assertEqual(lim.max_provider_turns, 20)
        self.assertEqual(lim.max_tool_calls, 40)
        self.assertEqual(lim.max_output_tokens, 512)
        lim2 = EvalLimits.from_env(
            {
                "ANTEX_EVAL_MAX_PROVIDER_TURNS": "5",
                "ANTEX_EVAL_BUDGET_REQUESTS": "7",
                "ANTEX_EVAL_MAX_OUTPUT_TOKENS": "128",
            }
        )
        self.assertEqual(lim2.max_provider_turns, 5)
        self.assertEqual(lim2.max_tool_calls, 7)
        self.assertEqual(lim2.max_output_tokens, 128)

    def test_provider_turns_clamped(self) -> None:
        lim = EvalLimits.from_env({"ANTEX_EVAL_MAX_PROVIDER_TURNS": "999"})
        self.assertEqual(lim.max_provider_turns, 20)

    def test_concurrency_above_one_rejected(self) -> None:
        with self.assertRaises(EvalLimitsError):
            EvalLimits.from_env({"ANTEX_EVAL_MAX_CONCURRENT_TRIALS": "2"})


class TestProviderJsonValidation(unittest.TestCase):
    def test_valid_minimal(self) -> None:
        data = {"choices": [{"message": {"role": "assistant", "content": "ok"}}]}
        self.assertEqual(validate_provider_chat_response(data), data)

    def test_malformed_structure(self) -> None:
        with self.assertRaises(ProviderResponseValidationError):
            validate_provider_chat_response([])
        with self.assertRaises(ProviderResponseValidationError):
            validate_provider_chat_response({"choices": []})

    def test_excessive_nesting(self) -> None:
        obj: dict = {"choices": [{"message": {"content": "x"}}]}
        cur: dict = obj["choices"][0]["message"]
        for _ in range(20):
            cur["n"] = {}
            cur = cur["n"]
        with self.assertRaises(ProviderResponseValidationError) as ctx:
            validate_provider_chat_response(obj, max_depth=4)
        self.assertEqual(ctx.exception.code, "json_too_deep")

    def test_tool_call_shape(self) -> None:
        bad = {
            "choices": [
                {
                    "message": {
                        "tool_calls": [{"id": "1", "function": {"name": "", "arguments": "{}"}}]
                    }
                }
            ]
        }
        with self.assertRaises(ProviderResponseValidationError):
            validate_provider_chat_response(bad)


if __name__ == "__main__":
    unittest.main()
