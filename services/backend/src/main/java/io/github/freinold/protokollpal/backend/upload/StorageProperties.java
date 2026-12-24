package io.github.freinold.protokollpal.backend.upload;

import org.springframework.boot.context.properties.ConfigurationProperties;

import java.net.URI;
import java.util.List;
import java.util.Objects;

@ConfigurationProperties("app.storage")
public record StorageProperties(
    URI endpoint,
    URI publicEndpoint,
    String accessKey,
    String secretKey,
    String bucket,
    String region,
    List<String> corsAllowedOrigins
) {

    public StorageProperties {
        Objects.requireNonNull(endpoint, "endpoint");
        Objects.requireNonNull(publicEndpoint, "publicEndpoint");
        Objects.requireNonNull(accessKey, "accessKey");
        Objects.requireNonNull(secretKey, "secretKey");
        Objects.requireNonNull(bucket, "bucket");
        Objects.requireNonNull(region, "region");
        Objects.requireNonNull(corsAllowedOrigins, "corsAllowedOrigins");
        if (corsAllowedOrigins.isEmpty()) {
            throw new IllegalArgumentException("At least one CORS origin is required");
        }
        corsAllowedOrigins = List.copyOf(corsAllowedOrigins);
    }

    @Override
    public String toString() {
        return "StorageProperties[endpoint=" + endpoint
            + ", publicEndpoint=" + publicEndpoint
            + ", accessKey=***, secretKey=***, bucket=" + bucket
            + ", region=" + region
            + ", corsAllowedOrigins=" + corsAllowedOrigins + "]";
    }
}
