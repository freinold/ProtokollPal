package io.github.freinold.protokollpal.backend.upload;

import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.security.oauth2.jwt.Jwt;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;

class UploadControllerTest {

    @Test
    void returnsTheJwtSubject() {
        Jwt jwt = Jwt.withTokenValue("token")
            .header("alg", "RS256")
            .subject("owner-1")
            .build();

        assertEquals("owner-1", UploadController.subject(jwt));
    }

    @Test
    void rejectsAMissingSubjectWithoutExposingClaimValues() {
        Jwt jwt = Jwt.withTokenValue("token")
            .header("alg", "RS256")
            .claim("preferred_username", "demo")
            .build();

        UploadException error = assertThrows(
            UploadException.class,
            () -> UploadController.subject(jwt));

        assertEquals(HttpStatus.FORBIDDEN, error.getStatus());
        assertEquals("Authenticated subject is required", error.getMessage());
        assertFalse(error.getMessage().contains("demo"));
    }
}
