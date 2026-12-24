package io.github.freinold.protokollpal.backend.upload;

import org.springframework.http.HttpStatus;

public final class UploadRules {

    public static final int MAX_PARTS = 10_000;

    private UploadRules() {
    }

    public static void requireValidIntentSize(long sizeBytes, long maximumBytes) {
        if (sizeBytes <= 0) {
            throw new UploadException(HttpStatus.BAD_REQUEST, "File must not be empty");
        }
        if (sizeBytes > maximumBytes) {
            throw new UploadException(HttpStatus.PAYLOAD_TOO_LARGE, "File exceeds the 2 GB limit");
        }
    }

    public static void requireMatchingCompletedSize(
        long declaredBytes,
        long actualBytes,
        long maximumBytes
    ) {
        if (actualBytes > maximumBytes) {
            throw new UploadException(HttpStatus.PAYLOAD_TOO_LARGE, "Uploaded file exceeds the 2 GB limit");
        }
        if (actualBytes != declaredBytes) {
            throw new UploadException(
                HttpStatus.UNPROCESSABLE_ENTITY,
                "Uploaded size does not match the declared size");
        }
    }

    public static int partCount(long sizeBytes, long partSizeBytes) {
        if (sizeBytes <= 0) {
            throw new UploadException(HttpStatus.BAD_REQUEST, "File must not be empty");
        }
        if (partSizeBytes <= 0) {
            throw new IllegalArgumentException("partSizeBytes must be positive");
        }
        long count = (sizeBytes - 1) / partSizeBytes + 1;
        if (count > MAX_PARTS) {
            throw new UploadException(
                HttpStatus.PAYLOAD_TOO_LARGE,
                "File requires more than 10,000 multipart parts");
        }
        return (int) count;
    }
}
