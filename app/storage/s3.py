from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.config import Settings


class S3Storage:
    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            region_name=settings.s3_region,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        )

    def download(self, object_key: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, object_key, str(destination))

    def upload(self, source: Path, object_key: str, content_type: str) -> None:
        self.client.upload_file(str(source), self.bucket, object_key, ExtraArgs={"ContentType": content_type})

    def exists(self, object_key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=object_key)
            return True
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise

    def read_text(self, object_key: str) -> str:
        response = self.client.get_object(Bucket=self.bucket, Key=object_key)
        return response["Body"].read().decode("utf-8")
