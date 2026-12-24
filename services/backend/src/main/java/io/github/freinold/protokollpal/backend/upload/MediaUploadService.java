package io.github.freinold.protokollpal.backend.upload;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.time.Clock;
import java.time.Instant;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

@Service
public class MediaUploadService {

    private static final int CONTENT_PREFIX_BYTES = 64 * 1024;

    private final MediaUploadRepository repository;
    private final RustfsStorage storage;
    private final MediaFormatRegistry formats;
    private final UploadProperties properties;
    private final StorageProperties storageProperties;
    private final Clock clock;

    public MediaUploadService(
        MediaUploadRepository repository,
        RustfsStorage storage,
        MediaFormatRegistry formats,
        UploadProperties properties,
        StorageProperties storageProperties,
        Clock clock
    ) {
        this.repository = repository;
        this.storage = storage;
        this.formats = formats;
        this.properties = properties;
        this.storageProperties = storageProperties;
        this.clock = clock;
    }

    public UploadDtos.UploadResponse createIntent(UploadDtos.IntentRequest request, String subject) {
        requireSubject(subject);
        UploadRules.requireValidIntentSize(request.sizeBytes(), properties.maxSizeBytes());
        MediaFormatDefinition filenameFormat = formats.findByFilename(request.filename())
            .orElseThrow(() -> new UploadException(
                HttpStatus.BAD_REQUEST,
                "Unsupported file extension"));
        MediaFormatDefinition declaredFormat = formats.findById(request.format())
            .orElseThrow(() -> new UploadException(
                HttpStatus.BAD_REQUEST,
                "Unsupported media format"));
        if (!filenameFormat.id().equals(declaredFormat.id())) {
            throw new UploadException(
                HttpStatus.BAD_REQUEST,
                "Filename extension does not match the declared format");
        }

        long partSize = properties.partSizeBytes();
        MediaUpload.Mode mode = request.sizeBytes() <= partSize
            ? MediaUpload.Mode.SINGLE
            : MediaUpload.Mode.MULTIPART;
        if (mode == MediaUpload.Mode.MULTIPART) {
            UploadRules.partCount(request.sizeBytes(), partSize);
        }

        storage.initializeBucket();
        UUID id = UUID.randomUUID();
        String objectKey = "originals/"
            + UUID.nameUUIDFromBytes(subject.getBytes(StandardCharsets.UTF_8))
            + "/" + id + "." + declaredFormat.extension();
        MediaUpload upload = new MediaUpload(
            id,
            subject,
            request.filename(),
            declaredFormat,
            request.sizeBytes(),
            storageProperties.bucket(),
            objectKey,
            mode,
            mode == MediaUpload.Mode.MULTIPART ? partSize : null,
            clock.instant().plus(properties.intentTtl()));

        RustfsStorage.PresignedUpload singleUpload = null;
        if (mode == MediaUpload.Mode.SINGLE) {
            singleUpload = storage.presignSingle(upload);
        } else {
            upload.multipartUploadId = storage.createMultipartUpload(upload);
        }

        MediaUpload saved;
        try {
            saved = repository.save(upload);
        } catch (RuntimeException error) {
            if (upload.multipartUploadId != null) {
                try {
                    storage.abortMultipartUpload(upload);
                } catch (RuntimeException abortError) {
                    error.addSuppressed(abortError);
                }
            }
            throw error;
        }
        return response(saved, singleUpload, List.of());
    }

    public UploadDtos.UploadResponse getUpload(UUID id, String subject) {
        MediaUpload upload = owned(id, subject);
        RustfsStorage.PresignedUpload presigned = null;
        if (upload.mode == MediaUpload.Mode.SINGLE
            && upload.status == MediaUpload.Status.INTENT_CREATED) {
            requireNotExpired(upload);
            presigned = storage.presignSingle(upload);
        }
        return response(upload, presigned, currentParts(upload));
    }

    public UploadDtos.PartUploadResponse createPartUpload(UUID id, int partNumber, String subject) {
        MediaUpload upload = owned(id, subject);
        requireMutable(upload);
        if (upload.mode != MediaUpload.Mode.MULTIPART) {
            throw new UploadException(
                HttpStatus.CONFLICT,
                "Single uploads do not have multipart parts");
        }
        if (partNumber < 1 || partNumber > upload.totalParts()) {
            throw new UploadException(HttpStatus.BAD_REQUEST, "Invalid multipart part number");
        }

        RustfsStorage.PresignedUpload presigned = storage.presignPart(upload, partNumber);
        if (upload.status != MediaUpload.Status.UPLOADING) {
            upload.status = MediaUpload.Status.UPLOADING;
            repository.save(upload);
        }
        return new UploadDtos.PartUploadResponse(presigned.url(), presigned.expiresAt());
    }

    public synchronized UploadDtos.UploadResponse completeUpload(UUID id, String subject) {
        MediaUpload upload = owned(id, subject);
        if (upload.status == MediaUpload.Status.COMPLETED) {
            return response(upload, null, List.of());
        }
        requireCompletable(upload);
        if (upload.status != MediaUpload.Status.VALIDATING) {
            upload.status = MediaUpload.Status.VALIDATING;
            upload.errorMessage = null;
            upload = repository.save(upload);
        }

        try {
            RustfsStorage.StoredObject stored;
            if (upload.objectVersionId == null) {
                if (upload.mode == MediaUpload.Mode.MULTIPART) {
                    List<UploadDtos.PartResponse> parts = storage.listParts(upload);
                    verifyParts(upload, parts);
                    String completedVersion = storage.completeMultipartUpload(upload, parts);
                    if (hasText(completedVersion)) {
                        upload.objectVersionId = completedVersion;
                        upload = repository.save(upload);
                    }
                }
                stored = storage.headObject(upload);
                pinVersion(upload, stored);
                upload.actualSizeBytes = stored.sizeBytes();
                upload = repository.save(upload);
            } else {
                stored = storage.headObject(upload);
                pinVersion(upload, stored);
                upload.actualSizeBytes = stored.sizeBytes();
            }

            UploadRules.requireMatchingCompletedSize(
                upload.declaredSizeBytes,
                stored.sizeBytes(),
                properties.maxSizeBytes());
            byte[] prefix = storage.readPrefix(upload, CONTENT_PREFIX_BYTES);
            MediaFormatDefinition format = registeredFormat(upload.mediaFormat);
            if (!format.matches(prefix)) {
                throw new UploadException(
                    HttpStatus.UNPROCESSABLE_ENTITY,
                    "Uploaded content does not match the declared " + format.id() + " format");
            }

            upload.actualFormat = format.id();
            upload.contentValidated = true;
            upload.status = MediaUpload.Status.COMPLETED;
            upload.completedAt = clock.instant();
            upload.errorMessage = null;
            upload = repository.save(upload);
            return response(upload, null, List.of());
        } catch (UploadException error) {
            if (isFinalValidation(error)) {
                markFailed(upload, error);
            }
            throw error;
        }
    }

    public synchronized UploadDtos.UploadResponse abortUpload(UUID id, String subject) {
        MediaUpload upload = owned(id, subject);
        if (upload.status == MediaUpload.Status.ABORTED) {
            return response(upload, null, List.of());
        }
        if (upload.mode != MediaUpload.Mode.MULTIPART) {
            throw new UploadException(
                HttpStatus.CONFLICT,
                "Only multipart uploads can be aborted");
        }
        if (upload.status == MediaUpload.Status.COMPLETED || upload.objectVersionId != null) {
            throw new UploadException(
                HttpStatus.CONFLICT,
                "Completed originals are immutable");
        }
        if (upload.status != MediaUpload.Status.INTENT_CREATED
            && upload.status != MediaUpload.Status.UPLOADING
            && upload.status != MediaUpload.Status.VALIDATING) {
            throw new UploadException(HttpStatus.CONFLICT, "Upload cannot be aborted in its current state");
        }

        storage.abortMultipartUpload(upload);
        upload.status = MediaUpload.Status.ABORTED;
        upload.completedAt = clock.instant();
        return response(repository.save(upload), null, List.of());
    }

    private MediaUpload owned(UUID id, String subject) {
        requireSubject(subject);
        return repository.findByIdAndOwnerSubject(id, subject)
            .orElseThrow(() -> new UploadException(HttpStatus.NOT_FOUND, "Upload not found"));
    }

    private void requireMutable(MediaUpload upload) {
        boolean acceptableStatus = upload.status == MediaUpload.Status.INTENT_CREATED
            || upload.status == MediaUpload.Status.UPLOADING
            || (upload.status == MediaUpload.Status.VALIDATING && upload.objectVersionId == null);
        if (!acceptableStatus) {
            throw new UploadException(HttpStatus.CONFLICT, "Upload is not accepting parts");
        }
        requireNotExpired(upload);
    }

    private void requireCompletable(MediaUpload upload) {
        boolean acceptableStatus = upload.status == MediaUpload.Status.INTENT_CREATED
            || upload.status == MediaUpload.Status.UPLOADING
            || upload.status == MediaUpload.Status.VALIDATING;
        if (!acceptableStatus) {
            throw new UploadException(HttpStatus.CONFLICT, "Upload cannot be completed in its current state");
        }
        if (upload.status != MediaUpload.Status.VALIDATING) {
            requireNotExpired(upload);
        }
    }

    private void requireNotExpired(MediaUpload upload) {
        if (!upload.expiresAt.isAfter(clock.instant())) {
            throw new UploadException(HttpStatus.GONE, "Upload intent has expired");
        }
    }

    private List<UploadDtos.PartResponse> currentParts(MediaUpload upload) {
        boolean canListParts = upload.mode == MediaUpload.Mode.MULTIPART
            && upload.multipartUploadId != null
            && (upload.status == MediaUpload.Status.INTENT_CREATED
                || upload.status == MediaUpload.Status.UPLOADING
                || (upload.status == MediaUpload.Status.VALIDATING && upload.objectVersionId == null));
        return canListParts ? storage.listParts(upload) : List.of();
    }

    private void verifyParts(MediaUpload upload, List<UploadDtos.PartResponse> parts) {
        int expectedCount = upload.totalParts();
        if (parts.size() != expectedCount) {
            throw new UploadException(
                HttpStatus.CONFLICT,
                "Upload is incomplete; expected " + expectedCount + " parts but found " + parts.size());
        }
        Map<Integer, UploadDtos.PartResponse> byNumber = new HashMap<>();
        for (UploadDtos.PartResponse part : parts) {
            if (byNumber.putIfAbsent(part.partNumber(), part) != null) {
                throw new UploadException(HttpStatus.CONFLICT, "Duplicate multipart part number");
            }
        }
        for (int partNumber = 1; partNumber <= expectedCount; partNumber++) {
            UploadDtos.PartResponse part = byNumber.get(partNumber);
            if (part == null) {
                throw new UploadException(HttpStatus.CONFLICT, "Multipart part " + partNumber + " is missing");
            }
            long expectedSize = Math.min(
                upload.partSizeBytes,
                upload.declaredSizeBytes - (long) (partNumber - 1) * upload.partSizeBytes);
            if (part.size() != expectedSize) {
                throw new UploadException(
                    HttpStatus.CONFLICT,
                    "Multipart part " + partNumber + " has an unexpected size");
            }
        }
    }

    private MediaFormatDefinition registeredFormat(String formatId) {
        return formats.findById(formatId)
            .orElseThrow(() -> new UploadException(
                HttpStatus.UNPROCESSABLE_ENTITY,
                "Declared media format is not registered"));
    }

    private void pinVersion(MediaUpload upload, RustfsStorage.StoredObject stored) {
        if (!hasText(stored.versionId())) {
            throw new UploadException(
                HttpStatus.BAD_GATEWAY,
                "RustFS did not return an object version ID");
        }
        if (hasText(upload.objectVersionId) && !upload.objectVersionId.equals(stored.versionId())) {
            throw new UploadException(
                HttpStatus.BAD_GATEWAY,
                "RustFS returned a different object version during completion");
        }
        upload.objectVersionId = stored.versionId();
    }

    private void markFailed(MediaUpload upload, UploadException error) {
        upload.status = MediaUpload.Status.FAILED;
        upload.contentValidated = false;
        upload.errorMessage = truncate(error.getMessage());
        repository.save(upload);
    }

    private boolean isFinalValidation(UploadException error) {
        return error.getStatus() == HttpStatus.PAYLOAD_TOO_LARGE
            || error.getStatus() == HttpStatus.UNPROCESSABLE_ENTITY;
    }

    private UploadDtos.UploadResponse response(
        MediaUpload upload,
        RustfsStorage.PresignedUpload presigned,
        List<UploadDtos.PartResponse> parts
    ) {
        return new UploadDtos.UploadResponse(
            upload.id,
            upload.originalFilename,
            upload.mediaFormat,
            upload.contentType,
            upload.declaredSizeBytes,
            upload.actualSizeBytes,
            upload.mode,
            upload.status,
            upload.partSizeBytes,
            upload.totalParts(),
            upload.expiresAt,
            upload.completedAt,
            presigned == null ? null : presigned.url(),
            upload.objectVersionId,
            upload.actualFormat,
            upload.contentValidated,
            upload.errorMessage,
            parts);
    }

    private static void requireSubject(String subject) {
        if (!hasText(subject)) {
            throw new UploadException(HttpStatus.FORBIDDEN, "Authenticated subject is required");
        }
    }

    private static boolean hasText(String value) {
        return value != null && !value.isBlank();
    }

    private static String truncate(String value) {
        if (value == null) {
            return "Upload validation failed";
        }
        return value.length() <= 1000 ? value : value.substring(0, 1000);
    }
}
