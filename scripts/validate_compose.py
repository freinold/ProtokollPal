#!/usr/bin/env python3
"""Validate Compose health dependencies and the rendered RefArch JSON."""

import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def environment_value(environment, key: str) -> str:
    if isinstance(environment, dict):
        value = environment.get(key)
    elif isinstance(environment, list):
        prefix = f"{key}="
        value = next(
            (item.split("=", 1)[1] for item in environment if item.startswith(prefix)),
            None,
        )
    else:
        value = None
    if not isinstance(value, str) or not value:
        raise ValueError(f"Gateway environment does not contain {key}")
    return value


def has_healthcheck(service: dict) -> bool:
    if service.get("healthcheck"):
        return True

    build = service.get("build")
    if isinstance(build, str):
        context = Path(build)
        dockerfile = Path("Dockerfile")
    elif isinstance(build, dict):
        context = Path(build.get("context", "."))
        dockerfile = Path(build.get("dockerfile", "Dockerfile"))
    else:
        return False

    # Rendered Compose files can live in /tmp; build contexts remain project-relative.
    if not context.is_absolute():
        context = ROOT / context
    dockerfile_path = dockerfile if dockerfile.is_absolute() else context / dockerfile
    try:
        lines = dockerfile_path.read_text().splitlines()
    except OSError:
        return False
    return any(re.match(r"^\s*HEALTHCHECK(?:\s|$)", line, re.IGNORECASE) for line in lines)


def validate(compose_path: Path, realm_path: Path) -> None:
    with compose_path.open() as stream:
        compose = yaml.safe_load(stream)
    services = compose["services"]
    errors = []

    for service_name, service in services.items():
        depends_on = service.get("depends_on", {}) or {}
        if not isinstance(depends_on, dict):
            continue
        for dependency, configuration in depends_on.items():
            if not isinstance(configuration, dict):
                continue
            if configuration.get("condition") != "service_healthy":
                continue
            target = services.get(dependency)
            if not target or not has_healthcheck(target):
                errors.append(
                    f"{service_name} requires healthy {dependency}, "
                    "but that service has no Compose or Dockerfile HEALTHCHECK"
                )

    if errors:
        raise ValueError("\n".join(errors))

    gateway_environment = services["gateway"]["environment"]
    raw_json = environment_value(gateway_environment, "SPRING_APPLICATION_JSON")
    json.loads(raw_json)

    with realm_path.open() as stream:
        json.load(stream)


def main() -> None:
    compose_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "compose.yaml"
    validate(compose_path, ROOT / "deploy/keycloak/realm-export.json")
    print(f"Valid Compose health dependencies, RefArch JSON, and realm JSON: {compose_path}")


if __name__ == "__main__":
    main()
