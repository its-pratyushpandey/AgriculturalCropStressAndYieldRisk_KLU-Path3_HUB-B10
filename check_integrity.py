from pathlib import Path
import csv
import hashlib

root = Path(__file__).resolve().parent
with (root / "reports/manifest.csv").open(encoding="utf-8", newline="") as handle:
    entries = list(csv.DictReader(handle))
failures = []
if not entries or len(set(entry["path"] for entry in entries)) != len(entries):
    raise SystemExit("Manifest is empty or contains duplicate paths.")
for entry in entries:
    path = (root / entry["path"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        failures.append(f"Missing or invalid file {entry['path']}")
        continue
    with path.open("rb") as handle:
        digest = hashlib.file_digest(handle, "sha256").hexdigest()
    if path.stat().st_size != int(entry["bytes"]) or digest != entry["sha256"]:
        failures.append(f"Modified file {entry['path']}")
if failures:
    raise SystemExit("\n".join(failures))
print(f"Verified sizes and SHA-256 digests for {len(entries):,} packaged files.")
