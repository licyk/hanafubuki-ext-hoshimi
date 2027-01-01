import hashlib
import json
import zipfile
from pathlib import Path

import jsonschema
from package import build

ROOT = Path(__file__).resolve().parents[1]


def test_update_feed_and_native_v2_package(tmp_path):
    archive = build(tmp_path)
    assert not (tmp_path / "latest-0.4.76.json").exists()
    feed = tmp_path / "latest.json"
    (entry,) = json.loads(feed.read_text(encoding="utf-8"))
    with zipfile.ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read("extension.json"))
        names = set(bundle.namelist())
        assert {"extension.json", "dist/index.js", "dist/style.css", "backend/main.py"} <= names
        assert not any(n.startswith(("ui/", "schemas/", "web/", "tests/")) for n in names)
        assert not any("__pycache__" in n or n.endswith(".zip") for n in names)
        assert "hanafubuki-extension.toml" not in names
        assert b"hanafubuki-extension==0.5.4" in bundle.read("requirements.txt")
        assert b"hoshimi==0.6.40" in bundle.read("requirements.txt")
        assert b"__hanafubukiRuntime" in bundle.read("dist/index.js")
    schema = ROOT / "web/node_modules/@hanafubuki/extension-sdk/schemas/extension.schema.json"
    jsonschema.validate(manifest, json.loads(schema.read_text(encoding="utf-8")))
    assert manifest["engines"]["hanafubuki"] == ">=0.5.4"
    assert manifest["update"]["url"].endswith(f"/{feed.name}")
    assert entry["version"] == manifest["version"]
    assert entry["download_url"].endswith(f"/v{entry['version']}/{archive.name}")
    assert entry["sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest()
