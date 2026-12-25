"""Validate the repository integration package without installing it anywhere."""

import json
import re
from pathlib import Path
from zipfile import ZipFile
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
component = root / "custom_components" / "away_control"
manifest = json.loads((component / "manifest.json").read_text())
assert re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", manifest["version"])
assert manifest["domain"] == "away_control"
assert manifest["requirements"] == []
assert manifest["config_flow"] is True
hacs = json.loads((root / "hacs.json").read_text())
assert hacs["homeassistant"] == "2026.12.2"
for file in ("strings.json", "translations/en.json", "translations/de.json"):
    data = json.loads((component / file).read_text())
    assert data["config"]["step"]["user"]["title"]
with TemporaryDirectory() as tmp:
    package = Path(tmp) / f"away_control-{manifest['version']}.zip"
    with ZipFile(package, "w") as archive:
        for path in sorted(component.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                archive.write(path, path.relative_to(root))
    with ZipFile(package) as archive:
        assert archive.testzip() is None
        assert "custom_components/away_control/manifest.json" in archive.namelist()
        assert "custom_components/away_control/panel.js" in archive.namelist()
        for variant in ("", "dark_"):
            for kind in ("icon", "logo"):
                for scale in ("", "@2x"):
                    filename = f"custom_components/away_control/brand/{variant}{kind}{scale}.png"
                    assert archive.read(filename).startswith(b"\x89PNG\r\n\x1a\n")
        assert manifest["version"] not in (component / "const.py").read_text()
        assert manifest["version"] not in (component / "panel.js").read_text()
        assert "custom_components/away_control/targets.py" in archive.namelist()
        assert (
            "custom_components/away_control/blueprint_import.py"
            not in archive.namelist()
        )
        assert not any(name.endswith((".pyc", ".env")) for name in archive.namelist())
        print(f"Package structure verified: {len(archive.namelist())} files")
