import copy
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "validate_compose", ROOT / "scripts/validate_compose.py"
)
assert SPEC is not None and SPEC.loader is not None
validate_compose = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(validate_compose)


def load_compose() -> dict:
    return yaml.safe_load((ROOT / "compose.yaml").read_text())


def write_compose(tmp_path: Path, compose: dict) -> Path:
    path = tmp_path / "compose.yaml"
    path.write_text(yaml.safe_dump(compose, sort_keys=False))
    return path


def validate(path: Path) -> None:
    validate_compose.validate(path, ROOT / "deploy/keycloak/realm-export.json")


def test_project_compose_has_valid_health_dependencies_and_json() -> None:
    validate(ROOT / "compose.yaml")


def test_frontend_dockerfile_healthcheck_satisfies_gateway_dependency() -> None:
    frontend = copy.deepcopy(load_compose()["services"]["frontend"])
    frontend.pop("healthcheck", None)
    assert validate_compose.has_healthcheck(frontend)


def test_gateway_environment_accepts_compose_list_form(tmp_path: Path) -> None:
    compose = copy.deepcopy(load_compose())
    gateway = compose["services"]["gateway"]
    gateway["environment"] = [f"{key}={value}" for key, value in gateway["environment"].items()]
    validate(write_compose(tmp_path, compose))


def test_healthy_dependency_without_any_probe_is_rejected(tmp_path: Path) -> None:
    compose = copy.deepcopy(load_compose())
    compose["services"]["frontend"] = {"image": "docker.io/library/nginx:stable-alpine"}
    with pytest.raises(ValueError, match="no Compose or Dockerfile HEALTHCHECK"):
        validate(write_compose(tmp_path, compose))


def test_demo_user_has_realm_offline_access_role() -> None:
    realm = json.loads((ROOT / "deploy/keycloak/realm-export.json").read_text())
    realm_roles = {role["name"] for role in realm["roles"]["realm"]}
    demo_user = next(user for user in realm["users"] if user["username"] == "demo")

    assert "offline_access" in realm_roles
    assert "offline_access" in demo_user["realmRoles"]


def test_backend_and_ai_share_the_configured_media_bucket() -> None:
    services = load_compose()["services"]
    expected = "${RUSTFS_MEDIA_BUCKET:-protokollpal-media}"

    assert services["backend"]["environment"].get("RUSTFS_MEDIA_BUCKET") == expected
    assert services["ai"]["environment"].get("RUSTFS_BUCKET") == expected
    assert "RUSTFS_BUCKET" not in services["backend"]["environment"]


def test_demo_user_has_stable_keycloak_subject_id() -> None:
    realm = json.loads((ROOT / "deploy/keycloak/realm-export.json").read_text())
    demo_user = next(user for user in realm["users"] if user["username"] == "demo")

    assert demo_user.get("id") == "708334d1-7b71-4671-8746-87adfdae5a2c"


def test_realm_clients_include_the_basic_subject_scope() -> None:
    realm = json.loads((ROOT / "deploy/keycloak/realm-export.json").read_text())
    basic = next(
        (scope for scope in realm.get("clientScopes", []) if scope.get("name") == "basic"),
        None,
    )

    assert basic is not None
    mappers = {mapper["protocolMapper"]: mapper for mapper in basic["protocolMappers"]}
    assert mappers["oidc-sub-mapper"]["config"]["access.token.claim"] == "true"
    assert "basic" in realm["defaultDefaultClientScopes"]
    for client in realm["clients"]:
        assert "basic" in client["defaultClientScopes"]


def test_keycloak_issuer_uses_fixed_external_hostname() -> None:
    compose = load_compose()
    services = compose["services"]
    external_url = "${KEYCLOAK_EXTERNAL_URL:-http://localhost:8100/auth}"
    external_issuer = f"{external_url}/realms/protokollpal"

    assert services["keycloak"]["environment"].get("KC_HOSTNAME") == external_url
    assert services["gateway"]["environment"].get("KEYCLOAK_ISSUER_URI") == external_issuer
    assert services["backend"]["environment"].get("KEYCLOAK_ISSUER_URI") == external_issuer
