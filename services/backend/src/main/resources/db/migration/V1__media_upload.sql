CREATE TABLE media_upload (
    id UUID PRIMARY KEY,
    version BIGINT NOT NULL,
    owner_subject VARCHAR(255) NOT NULL,
    original_filename VARCHAR(512) NOT NULL,
    media_format VARCHAR(64) NOT NULL,
    content_type VARCHAR(255) NOT NULL,
    declared_size_bytes BIGINT NOT NULL,
    bucket VARCHAR(255) NOT NULL,
    object_key VARCHAR(1024) NOT NULL UNIQUE,
    mode VARCHAR(16) NOT NULL,
    multipart_upload_id VARCHAR(1024),
    part_size_bytes BIGINT,
    status VARCHAR(32) NOT NULL,
    object_version_id VARCHAR(1024),
    actual_size_bytes BIGINT,
    actual_format VARCHAR(64),
    content_validated BOOLEAN NOT NULL DEFAULT FALSE,
    error_message VARCHAR(1000),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX idx_media_upload_owner_created
    ON media_upload (owner_subject, created_at);
