import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if (ROOT / "libs").is_dir():
    sys.path.insert(0, str(ROOT / "libs"))
elif (ROOT.parent.parent / "libs").is_dir():
    sys.path.insert(0, str(ROOT.parent.parent / "libs"))

from exit_codes import exit_code_from_manifest  # noqa: E402
from harness import EvalHarness  # noqa: E402

OUT = pathlib.Path(os.getenv("ANTEX_EVAL_OUTPUT", "/data/eval/results.json"))
CORPUS = pathlib.Path(os.getenv("ANTEX_EVAL_CORPUS", str(ROOT / "corpus" / "tasks.v1.json")))


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    harness = EvalHarness.from_env(corpus_path=CORPUS)
    manifest = harness.run()
    OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))
    return exit_code_from_manifest(manifest)


if __name__ == "__main__":
    raise SystemExit(main())
