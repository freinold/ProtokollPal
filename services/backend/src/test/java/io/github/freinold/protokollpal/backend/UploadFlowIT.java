package io.github.freinold.protokollpal.backend;

import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.ResultActions;
import org.springframework.test.web.servlet.request.RequestPostProcessor;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.context.WebApplicationContext;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.wait.strategy.Wait;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;
import software.amazon.awssdk.services.s3.S3Client;
import software.amazon.awssdk.services.s3.model.HeadObjectResponse;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Arrays;
import java.util.Map;
import java.util.UUID;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.security.test.web.servlet.setup.SecurityMockMvcConfigurers.springSecurity;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@Testcontainers
class UploadFlowIT {

    private static final String ACCESS_KEY = "test-access";
    private static final String SECRET_KEY = "test-secret";
    private static final String BUCKET = "protokollpal-upload-it";
    private static final int PART_SIZE = 5 * 1024 * 1024;

    @Container
    @ServiceConnection
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer(
        DockerImageName.parse("docker.io/library/postgres:19-alpine")
            .asCompatibleSubstituteFor("postgres"));

    @Container
    static final GenericContainer<?> RUSTFS = new GenericContainer<>(
        DockerImageName.parse("docker.io/rustfs/rustfs:1.1.0"))
        .withEnv("RUSTFS_ACCESS_KEY", ACCESS_KEY)
        .withEnv("RUSTFS_SECRET_KEY", SECRET_KEY)
        .withExposedPorts(9000)
        .waitingFor(Wait.forHttp("/health/ready").forPort(9000));

    @Autowired
    private WebApplicationContext context;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Autowired
    private S3Client s3Client;

    private MockMvc mockMvc;
    private HttpClient httpClient;

    @DynamicPropertySource
    static void storageProperties(DynamicPropertyRegistry registry) {
        String endpoint = "http://" + RUSTFS.getHost() + ":" + RUSTFS.getMappedPort(9000);
        registry.add("app.storage.endpoint", () -> endpoint);
        registry.add("app.storage.public-endpoint", () -> endpoint);
        registry.add("app.storage.access-key", () -> ACCESS_KEY);
        registry.add("app.storage.secret-key", () -> SECRET_KEY);
        registry.add("app.storage.bucket", () -> BUCKET);
        registry.add("app.storage.region", () -> "us-east-1");
        registry.add("app.storage.cors-allowed-origins", () -> "http://localhost:8080");
        registry.add("app.upload.part-size-bytes", () -> PART_SIZE);
    }

    @BeforeEach
    void setUp() {
        mockMvc = MockMvcBuilders.webAppContextSetup(context)
            .apply(springSecurity())
            .build();
        httpClient = HttpClient.newHttpClient();
    }

    @Test
    void createsIntentAndCompletesSingleUpload() throws Exception {
        byte[] content = wavBytes(46);

        MvcResult created = createIntent(user("owner-1"), "sample.wav", content.length, "wav")
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.mode").value("SINGLE"))
            .andExpect(jsonPath("$.status").value("INTENT_CREATED"))
            .andExpect(jsonPath("$.uploadUrl").isNotEmpty())
            .andReturn();
        JsonNode intent = json(created);
        String id = intent.get("id").asText();

        assertEquals(200, put(intent.get("uploadUrl").asText(), content));

        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"))
            .andExpect(jsonPath("$.actualSizeBytes").value(content.length))
            .andExpect(jsonPath("$.objectVersionId").isNotEmpty());

        Map<String, Object> row = jdbcTemplate.queryForMap(
            "SELECT status, declared_size_bytes, actual_size_bytes, object_version_id "
                + "FROM media_upload WHERE id = ?",
            UUID.fromString(id));
        assertEquals("COMPLETED", row.get("status"));
        assertEquals(Long.valueOf(content.length), row.get("declared_size_bytes"));
        assertEquals(Long.valueOf(content.length), row.get("actual_size_bytes"));
        assertNotNull(row.get("object_version_id"));
    }

    @Test
    void resumesSingleUploadWithFreshPresignedUrl() throws Exception {
        byte[] content = wavBytes(46);
        MvcResult created = createIntent(user("owner-1"), "resume.wav", content.length, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        String id = json(created).get("id").asText();

        MvcResult resumed = mockMvc.perform(get("/v1/uploads/{id}", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("INTENT_CREATED"))
            .andExpect(jsonPath("$.uploadUrl").isNotEmpty())
            .andReturn();
        assertEquals(200, put(json(resumed).get("uploadUrl").asText(), content));

        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"));
    }

    @Test
    void rejectsCompletionBeforeAnyBytesAreUploaded() throws Exception {
        MvcResult created = createIntent(user("owner-1"), "missing.wav", 46, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        String id = json(created).get("id").asText();

        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.containsString("object")));
    }

    @Test
    void rejectsOversizeIntentSizeMismatchAndInvalidContent() throws Exception {
        createIntent(user("owner-1"), "too-large.wav", 2_000_000_001L, "wav")
            .andExpect(status().isPayloadTooLarge());

        byte[] content = wavBytes(46);
        MvcResult mismatch = createIntent(user("owner-1"), "mismatch.wav", content.length - 1, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        JsonNode mismatchIntent = json(mismatch);
        assertEquals(200, put(mismatchIntent.get("uploadUrl").asText(), content));
        mockMvc.perform(post("/v1/uploads/{id}/complete", mismatchIntent.get("id").asText())
                .with(user("owner-1")))
            .andExpect(status().isUnprocessableEntity())
            .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.containsString("size")));

        byte[] invalid = "not wave".getBytes(StandardCharsets.UTF_8);
        MvcResult invalidContent = createIntent(user("owner-1"), "invalid.wav", invalid.length, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        JsonNode invalidIntent = json(invalidContent);
        assertEquals(200, put(invalidIntent.get("uploadUrl").asText(), invalid));
        mockMvc.perform(post("/v1/uploads/{id}/complete", invalidIntent.get("id").asText())
                .with(user("owner-1")))
            .andExpect(status().isUnprocessableEntity())
            .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.containsString("content")));
    }

    @Test
    void enforcesRoleAndOwnership() throws Exception {
        mockMvc.perform(post("/v1/uploads")
                .contentType(MediaType.APPLICATION_JSON)
                .content(intentJson("sample.wav", 46, "wav")))
            .andExpect(status().isUnauthorized());

        mockMvc.perform(post("/v1/uploads")
                .with(jwt().authorities(() -> "ROLE_admin"))
                .contentType(MediaType.APPLICATION_JSON)
                .content(intentJson("sample.wav", 46, "wav")))
            .andExpect(status().isForbidden());

        MvcResult created = createIntent(user("owner-1"), "sample.wav", 46, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        String id = json(created).get("id").asText();

        mockMvc.perform(get("/v1/uploads/{id}", id).with(user("owner-2")))
            .andExpect(status().isNotFound());
        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-2")))
            .andExpect(status().isNotFound());
    }

    @Test
    void resumesMultipartUploadAndCompletesVerifiedParts() throws Exception {
        byte[] content = wavBytes(PART_SIZE + 2);

        MvcResult created = createIntent(user("owner-1"), "large.wav", content.length, "wav")
            .andExpect(status().isCreated())
            .andExpect(jsonPath("$.mode").value("MULTIPART"))
            .andExpect(jsonPath("$.partSizeBytes").value(PART_SIZE))
            .andExpect(jsonPath("$.totalParts").value(2))
            .andReturn();
        JsonNode intent = json(created);
        String id = intent.get("id").asText();

        MvcResult firstPart = mockMvc.perform(post("/v1/uploads/{id}/parts/1", id)
                .with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.uploadUrl").isNotEmpty())
            .andReturn();
        assertEquals(200, put(json(firstPart).get("uploadUrl").asText(),
            Arrays.copyOfRange(content, 0, PART_SIZE)));

        mockMvc.perform(get("/v1/uploads/{id}", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.parts[0].partNumber").value(1))
            .andExpect(jsonPath("$.parts[0].size").value(PART_SIZE));

        MvcResult secondPart = mockMvc.perform(post("/v1/uploads/{id}/parts/2", id)
                .with(user("owner-1")))
            .andExpect(status().isOk())
            .andReturn();
        assertEquals(200, put(json(secondPart).get("uploadUrl").asText(),
            Arrays.copyOfRange(content, PART_SIZE, content.length)));

        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"))
            .andExpect(jsonPath("$.actualSizeBytes").value(content.length));
    }

    @Test
    void abortsOnlyUnfinishedMultipartUploads() throws Exception {
        byte[] content = wavBytes(PART_SIZE + 2);
        MvcResult created = createIntent(user("owner-1"), "abort.wav", content.length, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        String id = json(created).get("id").asText();

        mockMvc.perform(post("/v1/uploads/{id}/abort", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("ABORTED"));
        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isConflict());

        MvcResult single = createIntent(user("owner-1"), "single.wav", 46, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        mockMvc.perform(post("/v1/uploads/{id}/abort", json(single).get("id").asText())
                .with(user("owner-1")))
            .andExpect(status().isConflict());
    }

    @Test
    void completedOriginalKeepsItsValidatedVersionAfterOverwrite() throws Exception {
        byte[] original = wavBytes(46);
        MvcResult created = createIntent(user("owner-1"), "versioned.wav", original.length, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        JsonNode intent = json(created);
        String id = intent.get("id").asText();
        String uploadUrl = intent.get("uploadUrl").asText();
        assertEquals(200, put(uploadUrl, original));

        MvcResult completed = mockMvc.perform(post("/v1/uploads/{id}/complete", id)
                .with(user("owner-1")))
            .andExpect(status().isOk())
            .andReturn();
        String versionId = json(completed).get("objectVersionId").asText();

        assertEquals(200, put(uploadUrl, wavBytes(47)));

        mockMvc.perform(get("/v1/uploads/{id}", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.objectVersionId").value(versionId))
            .andExpect(jsonPath("$.actualSizeBytes").value(original.length));
        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.objectVersionId").value(versionId))
            .andExpect(jsonPath("$.actualSizeBytes").value(original.length));

        Map<String, Object> row = jdbcTemplate.queryForMap(
            "SELECT bucket, object_key FROM media_upload WHERE id = ?",
            UUID.fromString(id));
        String bucket = (String) row.get("bucket");
        String objectKey = (String) row.get("object_key");
        HeadObjectResponse pinned = s3Client.headObject(builder -> builder
            .bucket(bucket)
            .key(objectKey)
            .versionId(versionId));
        HeadObjectResponse latest = s3Client.headObject(builder -> builder
            .bucket(bucket)
            .key(objectKey));
        assertEquals(Long.valueOf(original.length), pinned.contentLength());
        assertEquals(Long.valueOf(47), latest.contentLength());
        assertNotEquals(versionId, latest.versionId());
    }

    @Test
    void recoversFromIncompleteAndWrongSizedMultipartParts() throws Exception {
        byte[] content = wavBytes(PART_SIZE + 2);
        MvcResult created = createIntent(user("owner-1"), "recover.wav", content.length, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        String id = json(created).get("id").asText();

        MvcResult firstPart = mockMvc.perform(post("/v1/uploads/{id}/parts/1", id)
                .with(user("owner-1")))
            .andExpect(status().isOk())
            .andReturn();
        assertEquals(200, put(json(firstPart).get("uploadUrl").asText(),
            Arrays.copyOfRange(content, 0, PART_SIZE)));
        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.containsString("incomplete")));

        MvcResult wrongSecondPart = mockMvc.perform(post("/v1/uploads/{id}/parts/2", id)
                .with(user("owner-1")))
            .andExpect(status().isOk())
            .andReturn();
        assertEquals(200, put(json(wrongSecondPart).get("uploadUrl").asText(),
            Arrays.copyOfRange(content, PART_SIZE, PART_SIZE + 1)));
        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.detail").value(org.hamcrest.Matchers.containsString("unexpected size")));

        MvcResult correctSecondPart = mockMvc.perform(post("/v1/uploads/{id}/parts/2", id)
                .with(user("owner-1")))
            .andExpect(status().isOk())
            .andReturn();
        assertEquals(200, put(json(correctSecondPart).get("uploadUrl").asText(),
            Arrays.copyOfRange(content, PART_SIZE, content.length)));
        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("COMPLETED"))
            .andExpect(jsonPath("$.actualSizeBytes").value(content.length));
    }

    @Test
    void rejectsExpiredSingleUploadIntents() throws Exception {
        MvcResult created = createIntent(user("owner-1"), "expired.wav", 46, "wav")
            .andExpect(status().isCreated())
            .andReturn();
        String id = json(created).get("id").asText();
        jdbcTemplate.update(
            "UPDATE media_upload SET expires_at = ? WHERE id = ?",
            java.sql.Timestamp.from(Instant.now().minusSeconds(60)),
            UUID.fromString(id));

        mockMvc.perform(get("/v1/uploads/{id}", id).with(user("owner-1")))
            .andExpect(status().isGone());
        mockMvc.perform(post("/v1/uploads/{id}/complete", id).with(user("owner-1")))
            .andExpect(status().isGone());
    }

    private ResultActions createIntent(
        RequestPostProcessor user,
        String filename,
        long size,
        String format
    ) throws Exception {
        return mockMvc.perform(post("/v1/uploads")
            .with(user)
            .contentType(MediaType.APPLICATION_JSON)
            .content(intentJson(filename, size, format)));
    }

    private String intentJson(String filename, long size, String format) throws Exception {
        return objectMapper.writeValueAsString(Map.of(
            "filename", filename,
            "sizeBytes", size,
            "format", format));
    }

    private RequestPostProcessor user(String subject) {
        return jwt()
            .authorities(() -> "ROLE_user")
            .jwt(builder -> builder.subject(subject));
    }

    private JsonNode json(MvcResult result) throws Exception {
        return objectMapper.readTree(result.getResponse().getContentAsByteArray());
    }

    private int put(String url, byte[] content) throws Exception {
        HttpRequest request = HttpRequest.newBuilder(URI.create(url))
            .PUT(HttpRequest.BodyPublishers.ofByteArray(content))
            .build();
        HttpResponse<Void> response = httpClient.send(
            request,
            HttpResponse.BodyHandlers.discarding());
        return response.statusCode();
    }

    private static byte[] wavBytes(int size) {
        assertFalse(size < 46);
        byte[] bytes = new byte[size];
        ascii(bytes, 0, "RIFF");
        littleEndianInt(bytes, 4, size - 8);
        ascii(bytes, 8, "WAVE");
        ascii(bytes, 12, "fmt ");
        littleEndianInt(bytes, 16, 16);
        littleEndianShort(bytes, 20, 1);
        littleEndianShort(bytes, 22, 1);
        littleEndianInt(bytes, 24, 16_000);
        littleEndianInt(bytes, 28, 32_000);
        littleEndianShort(bytes, 32, 2);
        littleEndianShort(bytes, 34, 16);
        ascii(bytes, 36, "data");
        littleEndianInt(bytes, 40, size - 44);
        return bytes;
    }

    private static void ascii(byte[] target, int offset, String value) {
        byte[] source = value.getBytes(StandardCharsets.US_ASCII);
        System.arraycopy(source, 0, target, offset, source.length);
    }

    private static void littleEndianInt(byte[] target, int offset, int value) {
        target[offset] = (byte) value;
        target[offset + 1] = (byte) (value >>> 8);
        target[offset + 2] = (byte) (value >>> 16);
        target[offset + 3] = (byte) (value >>> 24);
    }

    private static void littleEndianShort(byte[] target, int offset, int value) {
        target[offset] = (byte) value;
        target[offset + 1] = (byte) (value >>> 8);
    }
}
