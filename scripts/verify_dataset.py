"""Check approved hashes and reproduce P1 without overwriting the baseline."""
import hashlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import analyze_dataset as audit

REPORT_DIGESTS = {
    "dataset-analysis.json": "81f3dfe770d7804b96277ba60efe5e1b00dc44de1ba80ea08c008d7d3ae58760",
    "dataset-analysis.md": "03bb378add341d1896b875be3bf9f151090f5083ea4da740d6999d52ce82867c",
    "dataset-security-findings.md": (
        "9bae7b7249c137f4d3fdbc670bd13a4188a4ee88a053c4c7e1e906f9097f2575"
    ),
    "evaluation-intent-matrix.md": (
        "102a669229218767e269212531accbe9e3d15ea5b2d91b8ee41c4f9cbaeb9cff"
    ),
}


def verify():
    baseline = audit.DOC
    manifest = (audit.ROOT / "data.sha256").read_text("ascii").splitlines()
    expected = {name: digest for digest, name in (line.split("  ") for line in manifest)}
    files = audit.inventory()
    if len(manifest) != 6 or len(files) != 6 or {
        k: v["sha256"] for k, v in files.items()
    } != expected:
        raise SystemExit("P1 inventory or SHA-256 mismatch")
    print(sys.version, "six source hashes match")
    with TemporaryDirectory() as tmp:
        audit.DOC = Path(tmp)
        try:
            audit.main()
            reports = sorted(audit.DOC.iterdir())
            if {report.name for report in reports} != REPORT_DIGESTS.keys():
                raise SystemExit("Expected four P1 outputs")
            for report in reports:
                body = report.read_bytes()
                digest = hashlib.sha256(body).hexdigest()
                if digest != REPORT_DIGESTS[report.name]:
                    raise SystemExit(f"P1 digest mismatch: {report.name}")
                original = baseline / report.name
                if original.exists() and body != original.read_bytes():
                    raise SystemExit(f"P1 output drift: {report.name}")
                print(report.name, "matched" if original.exists() else "digest verified", digest)
        finally:
            audit.DOC = baseline
    if audit.inventory() != files:
        raise SystemExit("Source changed after audit")


if __name__ == "__main__":
    verify()
