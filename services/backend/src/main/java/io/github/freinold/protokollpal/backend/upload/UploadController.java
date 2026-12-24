package io.github.freinold.protokollpal.backend.upload;

import jakarta.validation.Valid;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.UUID;

@RestController
@RequestMapping("/v1/uploads")
public class UploadController {

    private static final Logger LOGGER = LoggerFactory.getLogger(UploadController.class);

    private final MediaUploadService service;
    private final MediaFormatRegistry formats;

    public UploadController(MediaUploadService service, MediaFormatRegistry formats) {
        this.service = service;
        this.formats = formats;
    }

    @GetMapping("/formats")
    public List<UploadDtos.FormatResponse> formats() {
        return formats.all().stream()
            .map(format -> new UploadDtos.FormatResponse(
                format.id(),
                format.extension(),
                format.contentType(),
                format.kind()))
            .toList();
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    public UploadDtos.UploadResponse createIntent(
        @Valid @RequestBody UploadDtos.IntentRequest request,
        @AuthenticationPrincipal Jwt jwt
    ) {
        return service.createIntent(request, subject(jwt));
    }

    @GetMapping("/{id}")
    public UploadDtos.UploadResponse getUpload(
        @PathVariable UUID id,
        @AuthenticationPrincipal Jwt jwt
    ) {
        return service.getUpload(id, subject(jwt));
    }

    @PostMapping("/{id}/parts/{partNumber}")
    public UploadDtos.PartUploadResponse createPartUpload(
        @PathVariable UUID id,
        @PathVariable int partNumber,
        @AuthenticationPrincipal Jwt jwt
    ) {
        return service.createPartUpload(id, partNumber, subject(jwt));
    }

    @PostMapping("/{id}/complete")
    public UploadDtos.UploadResponse completeUpload(
        @PathVariable UUID id,
        @AuthenticationPrincipal Jwt jwt
    ) {
        return service.completeUpload(id, subject(jwt));
    }

    @PostMapping("/{id}/abort")
    public UploadDtos.UploadResponse abortUpload(
        @PathVariable UUID id,
        @AuthenticationPrincipal Jwt jwt
    ) {
        return service.abortUpload(id, subject(jwt));
    }

    static String subject(Jwt jwt) {
        if (jwt == null) {
            throw new UploadException(HttpStatus.FORBIDDEN, "Authenticated subject is required");
        }
        String subject = jwt.getSubject();
        if (subject == null || subject.isBlank()) {
            LOGGER.warn("JWT subject is missing; available claims: {}", jwt.getClaims().keySet());
            throw new UploadException(HttpStatus.FORBIDDEN, "Authenticated subject is required");
        }
        return subject;
    }
}
