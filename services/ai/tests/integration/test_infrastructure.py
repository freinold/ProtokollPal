"""Infrastructure integration tests using real Testcontainers."""

from collections.abc import Iterator
from contextlib import contextmanager
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import boto3
import psycopg
import pytest
from botocore.config import Config
from botocore.exceptions import ClientError
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

pytestmark = pytest.mark.integration

ACCESS_KEY = "test-access"
SECRET_KEY = "test-secret"


@contextmanager
def rustfs_client() -> Iterator[tuple[object, str]]:
    container = (
        DockerContainer("docker.io/rustfs/rustfs:1.1.0")
        .with_env("RUSTFS_ACCESS_KEY", ACCESS_KEY)
        .with_env("RUSTFS_SECRET_KEY", SECRET_KEY)
        .with_exposed_ports(9000)
        .waiting_for(HttpWaitStrategy(9000, "/health/ready"))
    )

    with container as rustfs:
        endpoint = f"http://127.0.0.1:{rustfs.get_exposed_port(9000)}"
        client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=ACCESS_KEY,
            aws_secret_access_key=SECRET_KEY,
            region_name="us-east-1",
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )
        yield client, endpoint


def put_bytes(url: str, body: bytes) -> str:
    request = Request(
        url,
        data=body,
        method="PUT",
        headers={"Content-Type": "application/octet-stream"},
    )
    with urlopen(request, timeout=30) as response:
        assert response.status == 200
        return response.headers.get("ETag", "")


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
    bucket = "protokollpal-test"
    with rustfs_client() as (client, _endpoint):
        client.create_bucket(Bucket=bucket)
        client.put_object(Bucket=bucket, Key="audio/sample.wav", Body=b"test-audio")

        buckets = client.list_buckets()["Buckets"]
        assert bucket in {entry["Name"] for entry in buckets}
        response = client.get_object(Bucket=bucket, Key="audio/sample.wav")
        assert response["Body"].read() == b"test-audio"


def test_rustfs_presigned_put_private_versions_and_restricted_cors() -> None:
    bucket = "protokollpal-presigned-test"
    key = "originals/sample.wav"
    allowed_origin = "https://app.example.invalid"
    rejected_origin = "https://rejected.example.invalid"

    with rustfs_client() as (client, endpoint):
        client.create_bucket(Bucket=bucket)
        client.put_bucket_versioning(
            Bucket=bucket,
            VersioningConfiguration={"Status": "Enabled"},
        )
        client.put_public_access_block(
            Bucket=bucket,
            PublicAccessBlockConfiguration={
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            },
        )
        client.put_bucket_cors(
            Bucket=bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedOrigins": [allowed_origin],
                        "AllowedMethods": ["PUT"],
                        "AllowedHeaders": ["*"],
                        "ExposeHeaders": ["ETag"],
                        "MaxAgeSeconds": 600,
                    }
                ]
            },
        )

        first_url = client.generate_presigned_url(
            "put_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=60,
            HttpMethod="PUT",
        )
        put_bytes(first_url, b"first version")
        first_head = client.head_object(Bucket=bucket, Key=key)
        first_version = first_head["VersionId"]

        second_url = client.generate_presigned_url(
            "put_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=60,
            HttpMethod="PUT",
        )
        put_bytes(second_url, b"second version with different bytes")
        second_head = client.head_object(Bucket=bucket, Key=key)

        assert second_head["VersionId"] != first_version
        original = client.get_object(Bucket=bucket, Key=key, VersionId=first_version)
        assert original["Body"].read() == b"first version"

        try:
            urlopen(f"{endpoint}/{bucket}/{key}", timeout=10)
            pytest.fail("anonymous access to a private original must fail")
        except HTTPError as error:
            assert error.code in {401, 403}

        preflight = Request(
            f"{endpoint}/{bucket}/{key}",
            method="OPTIONS",
            headers={
                "Origin": allowed_origin,
                "Access-Control-Request-Method": "PUT",
            },
        )
        with urlopen(preflight, timeout=10) as response:
            assert response.status in {200, 204}
            assert response.headers.get("Access-Control-Allow-Origin") == allowed_origin

        rejected_preflight = Request(
            f"{endpoint}/{bucket}/{key}",
            method="OPTIONS",
            headers={
                "Origin": rejected_origin,
                "Access-Control-Request-Method": "PUT",
            },
        )
        try:
            with urlopen(rejected_preflight, timeout=10) as response:
                assert response.headers.get("Access-Control-Allow-Origin") != rejected_origin
        except HTTPError as error:
            assert error.code in {400, 403}


def test_rustfs_resumable_multipart_with_presigned_parts_and_abort() -> None:
    bucket = "protokollpal-multipart-test"
    key = "originals/large.wav"
    first_part = b"a" * (5 * 1024 * 1024)
    last_part = b"last-part"

    with rustfs_client() as (client, _endpoint):
        client.create_bucket(Bucket=bucket)
        client.put_bucket_versioning(
            Bucket=bucket,
            VersioningConfiguration={"Status": "Enabled"},
        )
        upload_id = client.create_multipart_upload(Bucket=bucket, Key=key)["UploadId"]

        first_url = client.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": 1,
            },
            ExpiresIn=60,
            HttpMethod="PUT",
        )
        first_etag = put_bytes(first_url, first_part)

        listed = client.list_parts(Bucket=bucket, Key=key, UploadId=upload_id)
        assert [(part["PartNumber"], part["Size"]) for part in listed["Parts"]] == [
            (1, len(first_part))
        ]
        with pytest.raises(ClientError) as missing_object:
            client.head_object(Bucket=bucket, Key=key)
        assert missing_object.value.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}

        # A resumed client lists accepted parts and uploads only the missing part.
        resumed_parts = client.list_parts(Bucket=bucket, Key=key, UploadId=upload_id)["Parts"]
        assert [part["PartNumber"] for part in resumed_parts] == [1]
        last_url = client.generate_presigned_url(
            "upload_part",
            Params={
                "Bucket": bucket,
                "Key": key,
                "UploadId": upload_id,
                "PartNumber": 2,
            },
            ExpiresIn=60,
            HttpMethod="PUT",
        )
        last_etag = put_bytes(last_url, last_part)

        parts = client.list_parts(Bucket=bucket, Key=key, UploadId=upload_id)["Parts"]
        client.complete_multipart_upload(
            Bucket=bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={
                "Parts": [
                    {"PartNumber": part["PartNumber"], "ETag": part["ETag"]}
                    for part in sorted(parts, key=lambda part: part["PartNumber"])
                ]
            },
        )

        head = client.head_object(Bucket=bucket, Key=key)
        assert head["ContentLength"] == len(first_part) + len(last_part)
        assert head["VersionId"]
        completed = client.get_object(Bucket=bucket, Key=key)
        assert completed["Body"].read() == first_part + last_part
        assert first_etag != last_etag

        aborted_key = "originals/aborted.wav"
        aborted_upload_id = client.create_multipart_upload(Bucket=bucket, Key=aborted_key)[
            "UploadId"
        ]
        client.abort_multipart_upload(
            Bucket=bucket,
            Key=aborted_key,
            UploadId=aborted_upload_id,
        )
        with pytest.raises(ClientError) as aborted:
            client.list_parts(Bucket=bucket, Key=aborted_key, UploadId=aborted_upload_id)
        assert aborted.value.response["Error"]["Code"] == "NoSuchUpload"
