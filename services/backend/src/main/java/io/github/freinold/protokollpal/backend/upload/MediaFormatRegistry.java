package io.github.freinold.protokollpal.backend.upload;

import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

public class MediaFormatRegistry {

    private final List<MediaFormatDefinition> definitions;
    private final Map<String, MediaFormatDefinition> byId;
    private final Map<String, MediaFormatDefinition> byExtension;

    public MediaFormatRegistry(List<MediaFormatDefinition> definitions) {
        if (definitions.isEmpty()) {
            throw new IllegalArgumentException("At least one media format is required");
        }
        this.definitions = List.copyOf(definitions);
        Map<String, MediaFormatDefinition> ids = new HashMap<>();
        Map<String, MediaFormatDefinition> extensions = new HashMap<>();
        for (MediaFormatDefinition definition : definitions) {
            String id = normalize(definition.id());
            String extension = normalize(definition.extension());
            if (ids.putIfAbsent(id, definition) != null) {
                throw new IllegalArgumentException("Duplicate media format id: " + id);
            }
            if (extensions.putIfAbsent(extension, definition) != null) {
                throw new IllegalArgumentException("Duplicate media extension: " + extension);
            }
        }
        byId = Map.copyOf(ids);
        byExtension = Map.copyOf(extensions);
    }

    public static MediaFormatRegistry defaults() {
        return new MediaFormatRegistry(List.of(
            new MediaFormatDefinition(
                "mp4", "mp4", "video/mp4", MediaKind.VIDEO,
                content -> matchesAnyBrand(content,
                    Set.of("isom", "iso2", "iso3", "iso4", "iso5", "iso6",
                        "mp41", "mp42", "avc1", "dash", "msdh", "msix"))),
            new MediaFormatDefinition(
                "wav", "wav", "audio/wav", MediaKind.AUDIO,
                MediaFormatRegistry::matchesWav),
            new MediaFormatDefinition(
                "mp3", "mp3", "audio/mpeg", MediaKind.AUDIO,
                MediaFormatRegistry::matchesMp3),
            new MediaFormatDefinition(
                "m4a", "m4a", "audio/mp4", MediaKind.AUDIO,
                content -> matchesAnyBrand(content, Set.of("M4A ", "M4B "))),
            new MediaFormatDefinition(
                "flac", "flac", "audio/flac", MediaKind.AUDIO,
                content -> matchesAscii(content, 0, "fLaC")),
            new MediaFormatDefinition(
                "opus", "opus", "audio/ogg", MediaKind.AUDIO,
                content -> matchesOggCodec(content, "OpusHead")),
            new MediaFormatDefinition(
                "ogg", "ogg", "audio/ogg", MediaKind.AUDIO,
                content -> matchesOggCodec(content, "OpusHead", "\u0001vorbis", "\u0080theora")));
    }

    public List<MediaFormatDefinition> all() {
        return definitions;
    }

    public Optional<MediaFormatDefinition> findById(String id) {
        if (id == null) {
            return Optional.empty();
        }
        return Optional.ofNullable(byId.get(normalize(id)));
    }

    public Optional<MediaFormatDefinition> findByFilename(String filename) {
        if (filename == null) {
            return Optional.empty();
        }
        int separator = filename.lastIndexOf('.');
        if (separator < 0 || separator == filename.length() - 1) {
            return Optional.empty();
        }
        String extension = filename.substring(separator + 1);
        return Optional.ofNullable(byExtension.get(normalize(extension)));
    }

    private static String normalize(String value) {
        return value.toLowerCase(Locale.ROOT);
    }

    private static boolean matchesAnyBrand(byte[] content, Set<String> brands) {
        if (!matchesAscii(content, 4, "ftyp")) {
            return false;
        }
        return brands.stream().anyMatch(brand -> matchesAscii(content, 8, brand));
    }

    private static boolean matchesWav(byte[] content) {
        return matchesAscii(content, 0, "RIFF") && matchesAscii(content, 8, "WAVE");
    }

    private static boolean matchesMp3(byte[] content) {
        int limit = Math.min(content.length, 64 * 1024);
        for (int index = 0; index + 4 <= limit; index++) {
            if (isMp3FrameHeader(content, index)) {
                return true;
            }
        }
        return false;
    }

    private static boolean isMp3FrameHeader(byte[] content, int index) {
        int first = Byte.toUnsignedInt(content[index]);
        int second = Byte.toUnsignedInt(content[index + 1]);
        int third = Byte.toUnsignedInt(content[index + 2]);
        return first == 0xff
            && (second & 0xe0) == 0xe0
            && (second & 0x18) != 0x08
            && (second & 0x06) != 0
            && (third & 0xf0) != 0
            && (third & 0xf0) != 0xf0
            && (third & 0x0c) != 0x0c;
    }

    private static boolean matchesOggCodec(byte[] content, String... markers) {
        if (!matchesAscii(content, 0, "OggS")) {
            return false;
        }
        for (String marker : markers) {
            if (contains(content, marker.getBytes(StandardCharsets.ISO_8859_1))) {
                return true;
            }
        }
        return false;
    }

    private static boolean contains(byte[] content, byte[] marker) {
        if (marker.length == 0 || content.length < marker.length) {
            return false;
        }
        for (int offset = 0; offset <= content.length - marker.length; offset++) {
            boolean matches = true;
            for (int index = 0; index < marker.length; index++) {
                if (content[offset + index] != marker[index]) {
                    matches = false;
                    break;
                }
            }
            if (matches) {
                return true;
            }
        }
        return false;
    }

    private static boolean matchesAscii(byte[] content, int offset, String expected) {
        byte[] expectedBytes = expected.getBytes(StandardCharsets.US_ASCII);
        if (offset < 0 || offset + expectedBytes.length > content.length) {
            return false;
        }
        for (int index = 0; index < expectedBytes.length; index++) {
            if (content[offset + index] != expectedBytes[index]) {
                return false;
            }
        }
        return true;
    }
}
