#!/usr/bin/env python3
"""Exercise the RefArch browser OIDC login and cookie-to-token relay flow."""

import json
import os
import time
from http.cookiejar import DefaultCookiePolicy
from ipaddress import ip_address
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from requests.cookies import RequestsCookieJar, merge_cookies

GATEWAY_URL = os.getenv("GATEWAY_URL", "http://localhost:8080").rstrip("/")
USERNAME = os.getenv("DEMO_USERNAME", "demo")
PASSWORD = os.getenv("DEMO_PASSWORD", "demo")
TIMEOUT = 30


def is_loopback_hostname(hostname: str | None) -> bool:
    if not hostname:
        return False
    normalized = hostname.rstrip(".").lower()
    if normalized == "localhost" or normalized.endswith(".localhost"):
        return True
    try:
        return ip_address(normalized).is_loopback
    except ValueError:
        return False


class LoopbackSecureCookiePolicy(DefaultCookiePolicy):
    """Mirror trustworthy-loopback behavior without relaxing other HTTP hosts."""

    def return_ok_secure(self, cookie, request) -> bool:
        if cookie.secure and request.type not in self.secure_protocols:
            hostname = urlsplit(request.get_full_url()).hostname
            if is_loopback_hostname(hostname):
                return True
        return super().return_ok_secure(cookie, request)


class LoopbackSession(requests.Session):
    """Keep the loopback cookie policy on initial requests and redirects."""

    def __init__(self) -> None:
        super().__init__()
        self.cookies.set_policy(LoopbackSecureCookiePolicy())

    def prepare_request(self, request: requests.Request) -> requests.PreparedRequest:
        prepared = super().prepare_request(request)
        jar = RequestsCookieJar()
        jar.set_policy(self.cookies.get_policy())
        merge_cookies(jar, self.cookies)
        merge_cookies(jar, request.cookies)
        prepared.headers.pop("Cookie", None)
        prepared.prepare_cookies(jar)
        return prepared


def create_session() -> requests.Session:
    return LoopbackSession()


def login_form(response: requests.Response):
    soup = BeautifulSoup(response.text, "html.parser")
    return soup.find("form", id="kc-form-login")


def discover_login(session: requests.Session, response: requests.Response):
    """Find Keycloak's form, following only same-gateway OAuth2 start links."""
    for _ in range(3):
        form = login_form(response)
        if form is not None:
            return response, form

        soup = BeautifulSoup(response.text, "html.parser")
        link = soup.find(
            "a",
            href=lambda href: href and "/oauth2/authorization/" in href,
        )
        if link is None:
            return response, None

        target = urljoin(response.url, link["href"])
        gateway = urlsplit(GATEWAY_URL)
        candidate = urlsplit(target)
        if (candidate.scheme, candidate.netloc) != (gateway.scheme, gateway.netloc):
            return response, None

        response = session.get(
            target,
            headers={"Accept": "text/html"},
            timeout=TIMEOUT,
        )
        response.raise_for_status()

    return response, None


def get_json(session: requests.Session, path: str) -> dict:
    response = session.get(
        f"{GATEWAY_URL}{path}",
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def login(session: requests.Session) -> requests.Response:
    """Run the demo authorization-code login and return the final response.

    Raises RuntimeError when no Keycloak login form is reachable through the
    gateway or when Keycloak rejects the demo credentials.
    """
    form = None
    login_response = None
    attempts = []

    for path in ("/", "/api/backend/v1/status"):
        try:
            response = session.get(
                f"{GATEWAY_URL}{path}",
                headers={"Accept": "text/html"},
                timeout=TIMEOUT,
            )
            login_response, form = discover_login(session, response)
        except requests.RequestException as error:
            attempts.append(f"{path}: {error}")
            continue

        if form is not None:
            break
        attempts.append(f"{path}: HTTP {login_response.status_code}, no Keycloak login form")

    if form is None or login_response is None:
        raise RuntimeError("Could not start browser login; " + "; ".join(attempts))

    action = form.get("action")
    if not action:
        raise RuntimeError("Keycloak login form has no action URL")

    credentials = {
        field["name"]: field.get("value", "") for field in form.select('input[type="hidden"][name]')
    }
    credentials.update({"username": USERNAME, "password": PASSWORD})
    response = session.post(
        urljoin(login_response.url, action),
        data=credentials,
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    if login_form(response) is not None:
        raise RuntimeError("Keycloak rejected the demo login or returned the login form again")
    return response


def main() -> None:
    session = create_session()
    login(session)

    backend = get_json(session, "/api/backend/v1/status")
    assert backend == {"service": "backend", "status": "UP"}, backend
    ai = get_json(session, "/api/ai/health")
    assert ai.get("status") == "ok", ai

    result = {"browserLogin": "ok", "backend": backend, "ai": ai}
    refresh_after = int(os.getenv("VERIFY_TOKEN_REFRESH_SECONDS", "0"))
    if refresh_after > 0:
        time.sleep(refresh_after)
        result["refreshedBackend"] = get_json(session, "/api/backend/v1/status")
        result["tokenRefresh"] = "ok"

    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
