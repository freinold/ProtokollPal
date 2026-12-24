package io.github.freinold.protokollpal.backend.upload;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

public final class UploadDtos {

    private UploadDtos() {
    }

    public record FormatResponse(
        String id,
        String extension,
        String contentType,
        MediaKind kind
    ) {
    }

    public record IntentRequest(
        @NotBlank @Size(max = 512) String filename,
        @Positive long sizeBytes,
        @NotBlank String format
    ) {
    }

    public record PartResponse(
        int partNumber,
        long size,
        String eTag
    ) {
    }

    public record UploadResponse(
        UUID id,
        String originalFilename,
        String mediaFormat,
        String contentType,
        long declaredSizeBytes,
        Long actualSizeBytes,
        MediaUpload.Mode mode,
        MediaUpload.Status status,
        Long partSizeBytes,
        int totalParts,
        Instant expiresAt,
        Instant completedAt,
        String uploadUrl,
        String objectVersionId,
        String actualFormat,
        boolean contentValidated,
        String errorMessage,
        List<PartResponse> parts
    ) {
    }

    public record PartUploadResponse(
        String uploadUrl,
        Instant expiresAt
    ) {
    }
}
