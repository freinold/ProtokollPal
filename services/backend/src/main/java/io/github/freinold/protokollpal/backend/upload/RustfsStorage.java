package io.github.freinold.protokollpal.backend.upload;

import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Component;
import software.amazon.awssdk.awscore.presigner.PresignedRequest;
import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.AbortMultipartUploadRequest;
import software.amazon.awssdk.services.s3.model.BucketAlreadyExistsException;
import software.amazon.awssdk.services.s3.model.BucketAlreadyOwnedByYouException;
import software.amazon.awssdk.services.s3.model.BucketVersioningStatus;
import software.amazon.awssdk.services.s3.model.CORSConfiguration;
import software.amazon.awssdk.services.s3.model.CORSRule;
import software.amazon.awssdk.services.s3.model.CompleteMultipartUploadRequest;
import software.amazon.awssdk.services.s3.model.CompletedMultipartUpload;
import software.amazon.awssdk.services.s3.model.CompletedPart;
import software.amazon.awssdk.services.s3.model.CreateBucketRequest;
import software.amazon.awssdk.services.s3.model.CreateMultipartUploadRequest;
import software.amazon.awssdk.services.s3.model.GetBucketVersioningResponse;
import software.amazon.awssdk.services.s3.model.GetObjectRequest;
import software.amazon.awssdk.services.s3.model.HeadBucketRequest;
import software.amazon.awssdk.services.s3.model.HeadObjectRequest;
import software.amazon.awssdk.services.s3.model.HeadObjectResponse;
import software.amazon.awssdk.services.s3.model.ListPartsRequest;
import software.amazon.awssdk.services.s3.model.ListPartsResponse;
import software.amazon.awssdk.services.s3.model.NoSuchBucketException;
import software.amazon.awssdk.services.s3.model.NoSuchKeyException;
import software.amazon.awssdk.services.s3.model.PublicAccessBlockConfiguration;
import software.amazon.awssdk.services.s3.model.PutBucketCorsRequest;
import software.amazon.awssdk.services.s3.model.PutBucketVersioningRequest;
import software.amazon.awssdk.services.s3.model.PutObjectRequest;
import software.amazon.awssdk.services.s3.model.S3Exception;
import software.amazon.awssdk.services.s3.model.UploadPartRequest;
import software.amazon.awssdk.services.s3.model.VersioningConfiguration;
import software.amazon.awssdk.services.s3.presigner.S3Presigner;
import software.amazon.awssdk.services.s3.presigner.model.PresignedPutObjectRequest;
import software.amazon.awssdk.services.s3.presigner.model.PresignedUploadPartRequest;
import software.amazon.awssdk.services.s3.presigner.model.PutObjectPresignRequest;
import software.amazon.awssdk.services.s3.presigner.model.UploadPartPresignRequest;

import java.io.IOException;
import java.io.InputStream;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.function.Supplier;

@Component
public class RustfsStorage {

    public record PresignedUpload(String url, Instant expiresAt) {
    }

    public record StoredObject(long sizeBytes, String versionId) {
    }

    private final S3Client client;
    private final S3Presigner presigner;
    private final StorageProperties storageProperties;
    private final UploadProperties uploadProperties;
    private boolean initialized;

    public RustfsStorage(
        S3Client client,
        S3Presigner presigner,
        StorageProperties storageProperties,
        UploadProperties uploadProperties
    ) {
        this.client = client;
        this.presigner = presigner;
        this.storageProperties = storageProperties;
        this.uploadProperties = uploadProperties;
    }

    public synchronized void initializeBucket() {
        if (initialized) {
            return;
        }
        createBucketIfMissing();
        execute(() -> client.putBucketVersioning(PutBucketVersioningRequest.builder()
            .bucket(storageProperties.bucket())
            .versioningConfiguration(VersioningConfiguration.builder()
                .status(BucketVersioningStatus.ENABLED)
                .build())
            .build()));
        execute(() -> client.putPublicAccessBlock(b -> b
            .bucket(storageProperties.bucket())
            .publicAccessBlockConfiguration(PublicAccessBlockConfiguration.builder()
                .blockPublicAcls(true)
                .ignorePublicAcls(true)
                .blockPublicPolicy(true)
                .restrictPublicBuckets(true)
                .build())));
        execute(() -> client.putBucketCors(PutBucketCorsRequest.builder()
            .bucket(storageProperties.bucket())
            .corsConfiguration(CORSConfiguration.builder()
                .corsRules(CORSRule.builder()
                    .allowedOrigins(storageProperties.corsAllowedOrigins())
                    .allowedMethods("PUT")
                    .allowedHeaders("*")
                    .exposeHeaders("ETag")
                    .maxAgeSeconds(600)
                    .build())
                .build())
            .build()));

        GetBucketVersioningResponse versioning = execute(() -> client.getBucketVersioning(b -> b
            .bucket(storageProperties.bucket())));
        if (versioning.status() != BucketVersioningStatus.ENABLED) {
            throw new UploadException(
                HttpStatus.BAD_GATEWAY,
                "RustFS bucket versioning could not be enabled");
        }
        initialized = true;
    }

    public String createMultipartUpload(MediaUpload upload) {
        return execute(() -> client.createMultipartUpload(CreateMultipartUploadRequest.builder()
            .bucket(upload.bucket)
            .key(upload.objectKey)
            .build()).uploadId());
    }

    public void abortMultipartUpload(MediaUpload upload) {
        execute(() -> client.abortMultipartUpload(AbortMultipartUploadRequest.builder()
            .bucket(upload.bucket)
            .key(upload.objectKey)
            .uploadId(upload.multipartUploadId)
            .build()));
    }

    public PresignedUpload presignSingle(MediaUpload upload) {
        PresignedPutObjectRequest request = presigner.presignPutObject(
            PutObjectPresignRequest.builder()
                .signatureDuration(uploadProperties.urlTtl())
                .putObjectRequest(PutObjectRequest.builder()
                    .bucket(upload.bucket)
                    .key(upload.objectKey)
                    .build())
                .build());
        return presigned(request);
    }

    public PresignedUpload presignPart(MediaUpload upload, int partNumber) {
        PresignedUploadPartRequest request = presigner.presignUploadPart(
            UploadPartPresignRequest.builder()
                .signatureDuration(uploadProperties.urlTtl())
                .uploadPartRequest(UploadPartRequest.builder()
                    .bucket(upload.bucket)
                    .key(upload.objectKey)
                    .uploadId(upload.multipartUploadId)
                    .partNumber(partNumber)
                    .build())
                .build());
        return presigned(request);
    }

    public List<UploadDtos.PartResponse> listParts(MediaUpload upload) {
        List<UploadDtos.PartResponse> parts = new ArrayList<>();
        Integer marker = null;
        while (true) {
            Integer currentMarker = marker;
            ListPartsResponse response = execute(() -> client.listParts(ListPartsRequest.builder()
                .bucket(upload.bucket)
                .key(upload.objectKey)
                .uploadId(upload.multipartUploadId)
                .partNumberMarker(currentMarker)
                .build()));
            response.parts().forEach(part -> parts.add(new UploadDtos.PartResponse(
                part.partNumber(),
                part.size(),
                part.eTag())));
            if (!Boolean.TRUE.equals(response.isTruncated())) {
                break;
            }
            marker = response.nextPartNumberMarker();
            if (marker == null) {
                throw new UploadException(
                    HttpStatus.BAD_GATEWAY,
                    "RustFS returned an invalid multipart pagination marker");
            }
        }
        parts.sort(Comparator.comparingInt(UploadDtos.PartResponse::partNumber));
        return parts;
    }

    public String completeMultipartUpload(MediaUpload upload, List<UploadDtos.PartResponse> parts) {
        List<CompletedPart> completedParts = parts.stream()
            .map(part -> CompletedPart.builder()
                .partNumber(part.partNumber())
                .eTag(part.eTag())
                .build())
            .toList();
        return execute(() -> client.completeMultipartUpload(CompleteMultipartUploadRequest.builder()
            .bucket(upload.bucket)
            .key(upload.objectKey)
            .uploadId(upload.multipartUploadId)
            .multipartUpload(CompletedMultipartUpload.builder()
                .parts(completedParts)
                .build())
            .build())).versionId();
    }

    public StoredObject headObject(MediaUpload upload) {
        try {
            HeadObjectResponse response = client.headObject(HeadObjectRequest.builder()
                .bucket(upload.bucket)
                .key(upload.objectKey)
                .versionId(upload.objectVersionId)
                .build());
            return new StoredObject(response.contentLength(), response.versionId());
        } catch (NoSuchKeyException error) {
            throw missingObject(error);
        } catch (S3Exception error) {
            if (error.statusCode() == 404) {
                throw missingObject(error);
            }
            throw storageError(error);
        } catch (SdkException error) {
            throw storageError(error);
        }
    }

    private UploadException missingObject(S3Exception cause) {
        return new UploadException(
            HttpStatus.CONFLICT,
            "Uploaded object does not exist",
            cause);
    }

    public byte[] readPrefix(MediaUpload upload, int maximumBytes) {
        GetObjectRequest request = GetObjectRequest.builder()
            .bucket(upload.bucket)
            .key(upload.objectKey)
            .versionId(upload.objectVersionId)
            .range("bytes=0-" + (maximumBytes - 1))
            .build();
        try (InputStream input = execute(() -> client.getObject(request))) {
            return input.readNBytes(maximumBytes);
        } catch (IOException error) {
            throw new UploadException(
                HttpStatus.BAD_GATEWAY,
                "Could not read uploaded content",
                error);
        }
    }

    private PresignedUpload presigned(PresignedRequest request) {
        boolean browserCompatible = request.signedHeaders().size() == 1
            && request.signedHeaders().containsKey("host")
            && request.signedPayload().isEmpty();
        if (!browserCompatible) {
            throw new UploadException(
                HttpStatus.BAD_GATEWAY,
                "RustFS presigned URL requires unsupported signed headers: "
                    + request.signedHeaders().keySet());
        }
        return new PresignedUpload(request.url().toString(), request.expiration());
    }

    private void createBucketIfMissing() {
        try {
            client.headBucket(HeadBucketRequest.builder()
                .bucket(storageProperties.bucket())
                .build());
            return;
        } catch (NoSuchBucketException error) {
            createBucket();
        } catch (S3Exception error) {
            if (error.statusCode() != 404) {
                throw storageError(error);
            }
            createBucket();
        } catch (SdkException error) {
            throw storageError(error);
        }
    }

    private void createBucket() {
        try {
            client.createBucket(CreateBucketRequest.builder()
                .bucket(storageProperties.bucket())
                .build());
        } catch (BucketAlreadyOwnedByYouException | BucketAlreadyExistsException ignored) {
            // Another application instance initialized the bucket concurrently.
        } catch (S3Exception error) {
            throw storageError(error);
        } catch (SdkException error) {
            throw storageError(error);
        }
    }

    private <T> T execute(Supplier<T> operation) {
        try {
            return operation.get();
        } catch (SdkException error) {
            throw storageError(error);
        }
    }

    private UploadException storageError(SdkException error) {
        return new UploadException(HttpStatus.BAD_GATEWAY, "RustFS operation failed", error);
    }
}
