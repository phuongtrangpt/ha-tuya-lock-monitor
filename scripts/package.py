"""Build a ZIP containing the installable integration and reproducible source."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "vietphuong_tuya_lock_monitor"
version = json.loads((COMPONENT / "manifest.json").read_text())["version"]
output = ROOT / f"ha-tuya-lock-monitor-{version}.zip"
files = [
    *COMPONENT.glob("*.py"),
    *COMPONENT.glob("*.json"),
    COMPONENT / "services.yaml",
    *COMPONENT.glob("translations/*.json"),
    *ROOT.glob("tests/*.py"),
    *ROOT.glob("tests/fixtures/*.json"),
    ROOT / ".github/workflows/ci.yml",
    ROOT / "scripts/package.py",
    ROOT / "pyproject.toml",
    ROOT / "hacs.json",
    ROOT / "README.md",
    ROOT / "CHANGELOG.md",
    ROOT / "LICENSE",
    ROOT / "KIEM_THU.md",
]
with ZipFile(output, "w", ZIP_DEFLATED) as archive:
    for path in sorted(files):
        archive.write(path, path.relative_to(ROOT))
with ZipFile(output) as archive:
    assert archive.testzip() is None
    assert "custom_components/vietphuong_tuya_lock_monitor/manifest.json" in archive.namelist()
print(output)
