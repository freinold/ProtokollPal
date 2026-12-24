package io.github.freinold.protokollpal.backend.upload;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class UploadRulesTest {

    @Test
    void enforcesIntentAndCompletionSizeLimits() {
        UploadRules.requireValidIntentSize(2_000_000_000L, 2_000_000_000L);

        UploadException intentError = assertThrows(
            UploadException.class,
            () -> UploadRules.requireValidIntentSize(2_000_000_001L, 2_000_000_000L));
        assertEquals(HttpStatus.PAYLOAD_TOO_LARGE, intentError.getStatus());

        UploadException completionError = assertThrows(
            UploadException.class,
            () -> UploadRules.requireMatchingCompletedSize(100, 2_000_000_001L, 2_000_000_000L));
        assertEquals(HttpStatus.PAYLOAD_TOO_LARGE, completionError.getStatus());
    }

    @Test
    void rejectsEmptyFilesAndCompletionSizeMismatches() {
        assertThrows(
            UploadException.class,
            () -> UploadRules.requireValidIntentSize(0, 2_000_000_000L));

        UploadException mismatch = assertThrows(
            UploadException.class,
            () -> UploadRules.requireMatchingCompletedSize(100, 101, 2_000_000_000L));
        assertEquals(HttpStatus.UNPROCESSABLE_ENTITY, mismatch.getStatus());
    }

    @Test
    void calculatesPartCountsAndRejectsMoreThanTenThousandParts() {
        assertEquals(1, UploadRules.partCount(1, 16 * 1024 * 1024));
        assertEquals(2, UploadRules.partCount(16 * 1024 * 1024 + 1, 16 * 1024 * 1024));
        assertEquals(10_000, UploadRules.partCount(10_000L * 1024 * 1024, 1024 * 1024));

        assertThrows(
            UploadException.class,
            () -> UploadRules.partCount(10_001L * 1024 * 1024, 1024 * 1024));
    }
}
