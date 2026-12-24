# 2. Use RustFS for S3-compatible object storage

Date: 2026-12-24

## Status

Accepted

## Context

ProtokollPal needs private storage for original media, normalized audio, speaker reference clips, provider artifacts, and exports. The user explicitly selected RustFS and rejected MinIO.

## Decision

Run RustFS 1.1.0 in local Podman Compose and access it through S3-compatible APIs. Keep buckets private and configure endpoint, region, bucket names, and credentials through environment variables.

For uploads up to 2 GB, the backend authorizes an upload intent through the gateway and the browser uses short-lived presigned RustFS URLs with restricted CORS. Object existence, size, and actual media content are verified before processing.

## Consequences

- Application code is not coupled to a proprietary object-storage API.
- Large uploads do not need to be proxied through the Java backend.
- Presigned upload support and multipart behavior must be verified against RustFS before implementing the upload feature.
- A remote RustFS or another S3-compatible service can be targeted through configuration later.
