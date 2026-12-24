# 4. Use the existing RefArch gateway

Date: 2026-12-24

## Status

Accepted

## Context

The initial scaffold contained a custom Spring Cloud Gateway project. The user explicitly requested the existing RefArch gateway instead of custom gateway code.

## Decision

Use the prebuilt `ghcr.io/it-at-m/refarch/refarch-gateway:1.10.2` container image. Configure its existing routing, OAuth2/OIDC, cookie-to-JWT, CSRF, and token-relay capabilities through `SPRING_APPLICATION_JSON` and environment variables in Podman Compose.

Do not maintain a ProtokollPal gateway source directory, gateway Dockerfile, or gateway-specific CI build job. Browser routes use `/api/*`; machine clients use the RefArch `/clients/*` JWT routes. The pinned image's own `application.yml` supplies global `TokenRelay`, cookie-header removal, and XSRF-header removal filters.

## Consequences

- ProtokollPal inherits RefArch's maintained security filters and operational endpoints instead of reimplementing them.
- Gateway upgrades are deliberate image-version changes.
- Route and identity-provider configuration must be tested against the actual image with Testcontainers/Podman, especially issuer consistency, health patterns, and authenticated client routes.
- Browser authorization and issuer validation use the fixed external Keycloak URL. Token, JWK, and user-info endpoints use the internal container URL; Keycloak's fixed `KC_HOSTNAME` keeps the token issuer identical across both views.
- Secrets are passed as plain environment variables and resolved as Spring placeholders after JSON parsing, not interpolated into JSON text.
- Application services remain in the ProtokollPal monorepo; the gateway is an external, versioned component.
- The demo realm does not enforce PKCE until authorization-code/PKCE interoperability with the pinned gateway is proven. CI exercises a fresh browser authorization-code login and cookie-to-token relay. Refresh-before-relay has an optional expiry smoke test but is not enabled in the default CI run and remains production hardening work.

## References

- https://refarch.oss.muenchen.de/gateway.html
- https://github.com/it-at-m/refarch
- https://github.com/it-at-m/refarch/blob/refarch-gateway-1.10.2/refarch-gateway/src/main/resources/application.yml
