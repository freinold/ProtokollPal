package io.github.freinold.protokollpal.backend.upload;

import org.junit.jupiter.api.Test;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;

import java.net.URI;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.time.Instant;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

class UploadConfigTest {

    @Test
    void presignedSingleAndPartUploadsRequireOnlyBrowserSuppliedHeaders() {
        StorageProperties properties = new StorageProperties(
            URI.create("http://localhost:9000"),
            URI.create("http://localhost:9000"),
            "test-access",
            "test-secret",
            "protokollpal-test",
            "us-east-1",
            List.of("http://localhost:8080"));
        UploadProperties uploadProperties = new UploadProperties(
            2_000_000_000L,
            5 * 1024 * 1024,
            Duration.ofMinutes(15),
            Duration.ofHours(24));
        MediaFormatDefinition wav = new MediaFormatDefinition(
            "wav", "wav", "audio/wav", MediaKind.AUDIO, content -> true);

        try (S3Client client = new UploadConfig().s3Client(properties);
             S3Presigner presigner = new UploadConfig().s3Presigner(properties)) {
            RustfsStorage storage = new RustfsStorage(client, presigner, properties, uploadProperties);
            MediaUpload single = new MediaUpload(
                UUID.randomUUID(), "owner", "single.wav", wav, 46,
                properties.bucket(), "originals/single.wav", MediaUpload.Mode.SINGLE,
                null, Instant.now().plus(Duration.ofHours(1)));
            MediaUpload multipart = new MediaUpload(
                UUID.randomUUID(), "owner", "multipart.wav", wav, 6 * 1024 * 1024,
                properties.bucket(), "originals/multipart.wav", MediaUpload.Mode.MULTIPART,
                5L * 1024 * 1024, Instant.now().plus(Duration.ofHours(1)));
            multipart.multipartUploadId = "test-upload";

            RustfsStorage.PresignedUpload singleUpload = storage.presignSingle(single);
            RustfsStorage.PresignedUpload partUpload = storage.presignPart(multipart, 1);

            assertBrowserPut(singleUpload);
            assertBrowserPut(partUpload);
        }
    }

    private static void assertBrowserPut(RustfsStorage.PresignedUpload upload) {
        assertNotNull(upload.expiresAt());
        String query = URI.create(upload.url()).getRawQuery();
        String signedHeaders = Arrays.stream(query.split("&"))
            .filter(parameter -> parameter.startsWith("X-Amz-SignedHeaders="))
            .map(parameter -> parameter.substring("X-Amz-SignedHeaders=".length()))
            .map(parameter -> URLDecoder.decode(parameter, StandardCharsets.UTF_8))
            .findFirst()
            .orElseThrow();
        assertEquals("host", signedHeaders);
    }
}
