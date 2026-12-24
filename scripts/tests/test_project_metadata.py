import json
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_frontend_declares_mit_license() -> None:
    package = json.loads((ROOT / "frontend/package.json").read_text())

    assert package.get("license") == "MIT"


def test_ai_declares_mit_license() -> None:
    with (ROOT / "services/ai/pyproject.toml").open("rb") as stream:
        project = tomllib.load(stream)

    assert project["project"].get("license") == "MIT"


def test_backend_declares_mit_license() -> None:
    pom = ET.parse(ROOT / "services/backend/pom.xml")
    namespace = {"m": "http://maven.apache.org/POM/4.0.0"}

    license_name = pom.findtext("m:licenses/m:license/m:name", namespaces=namespace)

    assert license_name == "MIT"
