package io.github.freinold.protokollpal.backend.upload;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;
import java.util.UUID;

public interface MediaUploadRepository extends JpaRepository<MediaUpload, UUID> {

    Optional<MediaUpload> findByIdAndOwnerSubject(UUID id, String ownerSubject);
}
