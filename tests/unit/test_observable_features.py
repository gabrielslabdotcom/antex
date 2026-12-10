import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "libs"))

from antex_core.observable_features import (  # noqa: E402
    RequestObservation,
    apply_feature_decay,
    classify_observation,
    deterministic_jitter_ms,
)


class TestObservableFeatures(unittest.TestCase):
    def test_classify_invalid_object_ref_and_method_anomaly(self) -> None:
        obs_404 = RequestObservation(
            method="GET",
            route="/v1/users/nonexistent",
            status_code=404,
            internal_meta={"route_matched": "/v1/users/{id}"},
        )
        bumps = classify_observation(obs_404)
        self.assertEqual(bumps, [("parameter_fuzzing", 1.0, "INVALID_OBJECT_REF")])

        obs_405 = RequestObservation(
            method="DELETE",
            route="/v1/users",
            status_code=405,
            internal_meta={"route_matched": "/v1/users"},
        )
        self.assertEqual(
            classify_observation(obs_405),
            [("parameter_fuzzing", 1.0, "METHOD_ANOMALY")],
        )

    def test_classify_auth_oversize_and_malformed(self) -> None:
        obs = RequestObservation(
            method="POST",
            route="/v1/tickets",
            status_code=401,
            auth_denied=True,
        )
        self.assertEqual(
            classify_observation(obs),
            [("auth_failure_burst", 1.0, "AUTH_PROBE_BURST")],
        )

        obs_mal = RequestObservation(
            method="POST",
            route="/v1/tickets",
            status_code=400,
            malformed=True,
        )
        self.assertEqual(
            classify_observation(obs_mal),
            [("malformed_request_count", 1.0, "MALFORMED_REQUEST")],
        )

        obs_big = RequestObservation(
            method="POST",
            route="/v1/tickets",
            status_code=413,
            oversize=True,
        )
        self.assertEqual(
            classify_observation(obs_big),
            [("oversized_payload_attempt", 1.0, "OVERSIZE_ATTEMPT")],
        )

    def test_feature_decay_halves_at_half_life(self) -> None:
        features = {
            "route_enumeration_rate": 6.0,
            "auth_failure_burst": 4.0,
            "parameter_fuzzing": 2.0,
        }
        apply_feature_decay(features, elapsed_seconds=300.0, half_life_seconds=300.0)
        self.assertEqual(features["route_enumeration_rate"], 6.0)
        self.assertAlmostEqual(features["auth_failure_burst"], 2.0, places=5)
        self.assertAlmostEqual(features["parameter_fuzzing"], 1.0, places=5)

    def test_deterministic_jitter_is_bounded_and_stable(self) -> None:
        j1 = deterministic_jitter_ms("sess-abc", 3, 150)
        j2 = deterministic_jitter_ms("sess-abc", 3, 150)
        self.assertEqual(j1, j2)
        self.assertGreaterEqual(j1, 0)
        self.assertLessEqual(j1, 150)
        self.assertEqual(deterministic_jitter_ms("sess-abc", 3, 0), 0)


if __name__ == "__main__":
    unittest.main()
