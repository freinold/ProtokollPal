# ProtokollPal Backend

Spring Boot domain service for recordings, speaker profiles, transcript revisions, and exports.

## Local commands

Java 25 LTS and Maven are required when running outside containers:

```bash
mvn test
mvn spring-boot:run
```

`mvn test` runs fast unit tests. `mvn verify` also runs the PostgreSQL and real RustFS Testcontainers integration tests through Maven Failsafe, including single/multipart upload, authorization, validation, resume, expiry, abort, and version pinning. Configure the rootless Podman socket first as described in `docs/testing.md`:

```bash
export DOCKER_HOST=unix://${XDG_RUNTIME_DIR}/podman/podman.sock
export TESTCONTAINERS_RYUK_DISABLED=true
mvn verify
```

`mvn package` and `mvn verify` also generate `target/application.cdx.json` with
the dedicated `protokollpal-full-sbom` execution. Compile, provided, runtime,
system, and test scopes are included for the full build inventory. Spring
Boot's separate default execution writes its runtime document under
`target/classes/META-INF/sbom`. Plugin 2.9.3 emits CycloneDX 1.6, which the
repository-level merge normalizes to the 1.7 aggregate; see `../../sbom/README.md`.

The service listens on port `8082`. Its status endpoint is `GET /v1/status`; all non-actuator endpoints require a Keycloak-issued bearer token. OpenAPI is available at `/v3/api-docs` and Swagger UI at `/swagger-ui.html` after authentication.

For non-container use, the default issuer and JWK URLs point to `http://localhost:8100/auth/realms/protokollpal`. Compose keeps the issuer on that external URL and uses the internal `http://keycloak:8100/auth/realms/protokollpal` URL for the JWK set. Keycloak's fixed `KC_HOSTNAME` keeps the token issuer consistent across browser and container requests. Configuration is environment-driven; see `src/main/resources/application.yml` and the repository-level `.env.example`.
