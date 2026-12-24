"""Infrastructure integration tests using real Testcontainers."""

import boto3
import psycopg
import pytest
from botocore.config import Config
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

pytestmark = pytest.mark.integration


def test_postgres_accepts_queries() -> None:
    with (
        PostgresContainer(
            "docker.io/library/postgres:19-alpine",
            username="protokollpal",
            password="protokollpal-dev",
            dbname="protokollpal",
        ) as postgres,
        psycopg.connect(
            host=postgres.get_container_host_ip(),
            port=postgres.get_exposed_port(5432),
            user="protokollpal",
            password="protokollpal-dev",
            dbname="protokollpal",
        ) as connection,
        connection.cursor() as cursor,
    ):
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)


def test_rustfs_supports_s3_bucket_and_object_operations() -> None:
    access_key = "test-access"
    secret_key = "test-secret"
    bucket = "protokollpal-test"
    container = (
        DockerContainer("docker.io/rustfs/rustfs:1.1.0")
        .with_env("RUSTFS_ACCESS_KEY", access_key)
        .with_env("RUSTFS_SECRET_KEY", secret_key)
        .with_exposed_ports(9000)
        .waiting_for(HttpWaitStrategy(9000, "/health/ready"))
    )

    with container as rustfs:
        endpoint = f"http://127.0.0.1:{rustfs.get_exposed_port(9000)}"
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name="us-east-1",
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

        client.create_bucket(Bucket=bucket)
        client.put_object(Bucket=bucket, Key="audio/sample.wav", Body=b"test-audio")

        buckets = client.list_buckets()["Buckets"]
        assert bucket in {entry["Name"] for entry in buckets}
        response = client.get_object(Bucket=bucket, Key="audio/sample.wav")
        assert response["Body"].read() == b"test-audio"
