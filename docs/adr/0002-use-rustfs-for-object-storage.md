# 2. Use RustFS for S3-compatible object storage

Date: 2026-12-24

## Status

Accepted

## Context

ProtokollPal needs private storage for original media, normalized audio, speaker reference clips, provider artifacts, and exports. The user explicitly selected RustFS and rejected MinIO.

## Decision

Run RustFS 1.1.0 in local Podman Compose and access it through S3-compatible APIs. Keep buckets private and configure endpoint, region, bucket names, and credentials through environment variables.

For uploads up to 2,000,000,000 bytes, the backend authorizes an upload intent through the gateway and the browser uses short-lived presigned RustFS URLs with restricted CORS. Uploads up to 16 MiB use one PUT; larger uploads use multipart with 16 MiB parts and at most 10,000 parts. Presigned URLs expire after 15 minutes and resumable intents after 24 hours.

Buckets use versioning, public access block, and exact-origin CORS rather than public read access. Completion checks object existence, declared and actual size, and the registered media signature in at most the first 64 KiB. It stores the exact RustFS `versionId` with the upload. Deep FFmpeg validation and normalization remain Phase 2 preprocessing work, not a reason to proxy large uploads through the backend.

## Consequences

- Application code is not coupled to a proprietary object-storage API.
- Large uploads do not need to be proxied through the Java backend.
- Presigned upload support and multipart behavior must be verified against RustFS before implementing the upload feature.
- Completed originals have no update or delete endpoint. Abort is limited to unfinished multipart uploads.
- Replaying a presigned PUT can create a newer object version, but it cannot change the version ID and bytes that completion validated. Later processing must read the pinned version, not merely the latest object key.
- Browser POSTs through RefArch must echo its `XSRF-TOKEN` cookie as `X-XSRF-TOKEN`; direct RustFS PUTs use only the presigned URL and must not receive gateway cookies or CSRF headers.
- A remote RustFS or another S3-compatible service can be targeted through configuration later.
