package io.github.freinold.protokollpal.backend;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.jdbc.core.JdbcTemplate;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;

@SpringBootTest
@Testcontainers
class BackendApplicationIT {

    @Container
    @ServiceConnection
    static final PostgreSQLContainer POSTGRES = new PostgreSQLContainer(
        DockerImageName.parse("docker.io/library/postgres:19-alpine")
            .asCompatibleSubstituteFor("postgres"));

    @Autowired
    private JdbcTemplate jdbcTemplate;

    @Test
    void connectsToPostgresAndInitializesFlyway() {
        Integer result = jdbcTemplate.queryForObject("SELECT 1", Integer.class);
        String flywayTable = jdbcTemplate.queryForObject(
            "SELECT to_regclass('public.flyway_schema_history')", String.class);

        assertEquals(Integer.valueOf(1), result);
        assertNotNull(flywayTable);
    }
}
