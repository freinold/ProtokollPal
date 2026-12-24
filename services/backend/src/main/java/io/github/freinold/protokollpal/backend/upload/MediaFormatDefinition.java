package io.github.freinold.protokollpal.backend.upload;

import java.util.Objects;
import java.util.function.Predicate;

public record MediaFormatDefinition(
    String id,
    String extension,
    String contentType,
    MediaKind kind,
    Predicate<byte[]> signature
) {

    public MediaFormatDefinition {
        Objects.requireNonNull(id, "id");
        Objects.requireNonNull(extension, "extension");
        Objects.requireNonNull(contentType, "contentType");
        Objects.requireNonNull(kind, "kind");
        Objects.requireNonNull(signature, "signature");
    }

    public boolean matches(byte[] content) {
        return content != null && signature.test(content);
    }
}
