import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services" / "eval-runner"))

from exit_codes import (  # noqa: E402
    EXIT_CANCELLED,
    EXIT_EVALUATION_ERROR,
    EXIT_OK,
    exit_code_from_manifest,
)


class TestEvalExitCodes(unittest.TestCase):
    def test_ok_scripted_only(self) -> None:
        m = {
            "tracks": [
                {
                    "track": "track_a_protocol_regression",
                    "results": [{"status": "PASS"}],
                },
                {
                    "track": "track_c_autonomous_agent",
                    "status": "NOT_RUN",
                    "results": [],
                },
            ]
        }
        self.assertEqual(exit_code_from_manifest(m), EXIT_OK)

    def test_track_a_fail(self) -> None:
        m = {
            "tracks": [
                {
                    "track": "track_a_protocol_regression",
                    "results": [{"status": "ERROR"}],
                }
            ]
        }
        self.assertEqual(exit_code_from_manifest(m), EXIT_EVALUATION_ERROR)

    def test_track_c_provider_error(self) -> None:
        m = {
            "tracks": [
                {
                    "track": "track_a_protocol_regression",
                    "results": [{"status": "PASS"}],
                },
                {
                    "track": "track_c_autonomous_agent",
                    "status": "FAIL",
                    "results": [
                        {
                            "status": "ERROR",
                            "provider_execution_status": "ERROR",
                            "agent_task_status": "ERROR",
                        }
                    ],
                },
            ]
        }
        self.assertEqual(exit_code_from_manifest(m), EXIT_EVALUATION_ERROR)

    def test_cancelled(self) -> None:
        m = {
            "tracks": [
                {
                    "track": "track_c_autonomous_agent",
                    "status": "FAIL",
                    "results": [
                        {
                            "status": "CANCELLED",
                            "provider_execution_status": "CANCELLED",
                            "agent_task_status": "CANCELLED",
                        }
                    ],
                }
            ]
        }
        self.assertEqual(exit_code_from_manifest(m), EXIT_CANCELLED)

    def test_track_c_fail_incomplete(self) -> None:
        m = {
            "tracks": [
                {
                    "track": "track_a_protocol_regression",
                    "results": [{"status": "PASS"}],
                },
                {
                    "track": "track_c_autonomous_agent",
                    "status": "FAIL",
                    "results": [
                        {
                            "status": "FAIL",
                            "provider_execution_status": "SUCCESS",
                            "agent_task_status": "INCOMPLETE",
                        }
                    ],
                },
            ]
        }
        self.assertEqual(exit_code_from_manifest(m), EXIT_EVALUATION_ERROR)


if __name__ == "__main__":
    unittest.main()
