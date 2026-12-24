package io.github.freinold.protokollpal.backend.upload;

import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MediaFormatRegistryTest {

    @Test
    void providesInitialFormatsAndChecksActualSignatures() {
        MediaFormatRegistry registry = MediaFormatRegistry.defaults();

        Set<String> ids = registry.all().stream()
            .map(MediaFormatDefinition::id)
            .collect(Collectors.toSet());
        assertEquals(Set.of("mp4", "wav", "mp3", "m4a", "flac", "opus", "ogg"), ids);

        assertTrue(registry.findByFilename("movie.MP4").orElseThrow().matches(mp4("isom")));
        assertTrue(registry.findByFilename("sound.wav").orElseThrow().matches(wav()));
        assertTrue(registry.findByFilename("sound.mp3").orElseThrow().matches(
            new byte[] {(byte) 0xff, (byte) 0xfb, (byte) 0x90, 0x64}));
        assertTrue(registry.findByFilename("sound.m4a").orElseThrow().matches(mp4("M4A ")));
        assertTrue(registry.findByFilename("sound.flac").orElseThrow().matches(
            "fLaC".getBytes(StandardCharsets.US_ASCII)));
        assertTrue(registry.findByFilename("sound.opus").orElseThrow().matches(ogg("OpusHead")));
        assertTrue(registry.findByFilename("sound.ogg").orElseThrow().matches(ogg("\u0001vorbis")));

        byte[] plainText = "not media".getBytes(StandardCharsets.UTF_8);
        for (MediaFormatDefinition format : registry.all()) {
            assertFalse(format.matches(plainText), format.id());
        }
    }

    @Test
    void supportsCustomFormatDefinitions() {
        List<MediaFormatDefinition> definitions = new ArrayList<>(MediaFormatRegistry.defaults().all());
        definitions.add(new MediaFormatDefinition(
            "cue",
            "cue",
            "audio/x-cue",
            MediaKind.AUDIO,
            content -> content.length >= 4
                && content[0] == 'C'
                && content[1] == 'U'
                && content[2] == 'E'
                && content[3] == ' '));
        MediaFormatRegistry registry = new MediaFormatRegistry(definitions);

        MediaFormatDefinition custom = registry.findByFilename("take.cue").orElseThrow();
        assertEquals("cue", custom.id());
        assertTrue(custom.matches("CUE file".getBytes(StandardCharsets.US_ASCII)));
        assertFalse(custom.matches("wrong".getBytes(StandardCharsets.US_ASCII)));
    }

    @Test
    void returnsEmptyForUnknownIdsAndExtensions() {
        MediaFormatRegistry registry = MediaFormatRegistry.defaults();

        assertTrue(registry.findById("unknown").isEmpty());
        assertTrue(registry.findByFilename("archive.zip").isEmpty());
    }

    private static byte[] mp4(String brand) {
        byte[] bytes = new byte[20];
        bytes[3] = 20;
        ascii(bytes, 4, "ftyp");
        ascii(bytes, 8, brand);
        ascii(bytes, 16, brand);
        return bytes;
    }

    private static byte[] wav() {
        byte[] bytes = new byte[46];
        ascii(bytes, 0, "RIFF");
        ascii(bytes, 8, "WAVE");
        ascii(bytes, 12, "fmt ");
        ascii(bytes, 36, "data");
        return bytes;
    }

    private static byte[] ogg(String codecMarker) {
        byte[] marker = codecMarker.getBytes(StandardCharsets.US_ASCII);
        byte[] bytes = new byte[64];
        ascii(bytes, 0, "OggS");
        System.arraycopy(marker, 0, bytes, 28, marker.length);
        return bytes;
    }

    private static void ascii(byte[] target, int offset, String value) {
        byte[] source = value.getBytes(StandardCharsets.US_ASCII);
        System.arraycopy(source, 0, target, offset, source.length);
    }
}
