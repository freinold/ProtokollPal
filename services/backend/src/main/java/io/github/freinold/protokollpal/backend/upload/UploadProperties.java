package io.github.freinold.protokollpal.backend.upload;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.time.Duration;
import java.util.Objects;

@ConfigurationProperties("app.upload")
public record UploadProperties(
    long maxSizeBytes,
    long partSizeBytes,
    Duration urlTtl,
    Duration intentTtl
) {

    public UploadProperties {
        Objects.requireNonNull(urlTtl, "urlTtl");
        Objects.requireNonNull(intentTtl, "intentTtl");
        if (maxSizeBytes <= 0 || partSizeBytes <= 0) {
            throw new IllegalArgumentException("Upload size limits must be positive");
        }
        if (urlTtl.isZero() || urlTtl.isNegative() || intentTtl.isZero() || intentTtl.isNegative()) {
            throw new IllegalArgumentException("Upload durations must be positive");
        }
    }
}
