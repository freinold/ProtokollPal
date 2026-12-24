package io.github.freinold.protokollpal.backend.upload;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;
import jakarta.persistence.Version;

import java.time.Instant;
import java.util.UUID;

@Entity
@Table(name = "media_upload")
public class MediaUpload {

    public enum Mode {
        SINGLE,
        MULTIPART
    }

    public enum Status {
        INTENT_CREATED,
        UPLOADING,
        VALIDATING,
        COMPLETED,
        FAILED,
        ABORTED
    }

    @Id
    UUID id;

    @Version
    long version;

    @Column(name = "owner_subject", nullable = false)
    String ownerSubject;

    @Column(name = "original_filename", nullable = false, length = 512)
    String originalFilename;

    @Column(name = "media_format", nullable = false, length = 64)
    String mediaFormat;

    @Column(name = "content_type", nullable = false)
    String contentType;

    @Column(name = "declared_size_bytes", nullable = false)
    long declaredSizeBytes;

    @Column(nullable = false)
    String bucket;

    @Column(name = "object_key", nullable = false, unique = true, length = 1024)
    String objectKey;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 16)
    Mode mode;

    @Column(name = "multipart_upload_id", length = 1024)
    String multipartUploadId;

    @Column(name = "part_size_bytes")
    Long partSizeBytes;

    @Enumerated(EnumType.STRING)
    @Column(nullable = false, length = 32)
    Status status;

    @Column(name = "object_version_id", length = 1024)
    String objectVersionId;

    @Column(name = "actual_size_bytes")
    Long actualSizeBytes;

    @Column(name = "actual_format", length = 64)
    String actualFormat;

    @Column(name = "content_validated", nullable = false)
    boolean contentValidated;

    @Column(name = "error_message", length = 1000)
    String errorMessage;

    @Column(name = "created_at", nullable = false)
    Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    Instant updatedAt;

    @Column(name = "expires_at", nullable = false)
    Instant expiresAt;

    @Column(name = "completed_at")
    Instant completedAt;

    protected MediaUpload() {
    }

    public MediaUpload(
        UUID id,
        String ownerSubject,
        String originalFilename,
        MediaFormatDefinition format,
        long declaredSizeBytes,
        String bucket,
        String objectKey,
        Mode mode,
        Long partSizeBytes,
        Instant expiresAt
    ) {
        this.id = id;
        this.ownerSubject = ownerSubject;
        this.originalFilename = originalFilename;
        this.mediaFormat = format.id();
        this.contentType = format.contentType();
        this.declaredSizeBytes = declaredSizeBytes;
        this.bucket = bucket;
        this.objectKey = objectKey;
        this.mode = mode;
        this.partSizeBytes = partSizeBytes;
        this.status = Status.INTENT_CREATED;
        this.expiresAt = expiresAt;
    }

    public int totalParts() {
        if (mode == Mode.SINGLE) {
            return 1;
        }
        return UploadRules.partCount(declaredSizeBytes, partSizeBytes);
    }

    @PrePersist
    void onPersist() {
        Instant now = Instant.now();
        if (createdAt == null) {
            createdAt = now;
        }
        updatedAt = now;
    }

    @PreUpdate
    void onUpdate() {
        updatedAt = Instant.now();
    }
}
