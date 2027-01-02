"""Keep uploaded PDFs in a private Amazon S3 bucket.

Off unless S3_BUCKET is set, so the project still runs on a laptop with no AWS storage.

Credentials: the Bedrock API key only opens Bedrock. S3 needs its own IAM access key,
which boto3 reads from AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY. That key needs ONE
permission, s3:PutObject on this bucket's uploads/ folder. The app never reads, lists or
deletes, so a leaked key could not expose anybody's case file.
"""

import uuid
from pathlib import Path

import boto3
from botocore.config import Config

from src.config import settings


def save_pdf(path: Path) -> str | None:
    """Upload the file and return its key, or None when storage is switched off.

    The key is random. File names like "Sharma v. Sharma divorce.pdf" are personal
    data, and would otherwise show up in bucket listings and access logs.
    """
    if not settings.s3_bucket:
        return None
    key = f"uploads/{uuid.uuid4().hex}.pdf"
    client = boto3.client("s3", region_name=settings.s3_region or settings.aws_region,
                          config=Config(connect_timeout=10, read_timeout=30))
    client.put_object(Bucket=settings.s3_bucket, Key=key, Body=path.read_bytes(),
                      ContentType="application/pdf", ServerSideEncryption="AES256")
    return key
