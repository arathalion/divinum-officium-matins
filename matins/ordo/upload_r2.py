#!/usr/bin/env python3
"""Upload rendered core Ordo JSON files and merged manifest to Cloudflare R2.

Usage:
  python3 matins/ordo/upload_r2.py --dir /tmp/ordo

Expects R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY, R2_BUCKET (default: matutinum).
"""

import argparse
import json
import os
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_ordo import merge_manifest  # noqa: E402


def fetch_existing_manifest(s3, bucket, key):
    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(obj["Body"].read().decode("utf-8"))
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return None
        raise


def main():
    ap = argparse.ArgumentParser(description="Upload Ordo JSON files to R2.")
    ap.add_argument("--dir", required=True, help="Directory produced by build_ordo.py")
    args = ap.parse_args()

    src = Path(args.dir)
    local_manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))

    bucket = os.environ.get("R2_BUCKET", "matutinum")
    s3 = boto3.client(
        "s3",
        endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )

    built_entries = []
    for path in sorted((src / "base").glob("*/*/*.json")):
        rel = path.relative_to(src).as_posix()  # base/<cal>/<lang>/<year>.json
        parts = rel.split("/")
        cal, lang, year = parts[1], parts[2], int(parts[3][:-5])
        key = f"ordo/{rel}"
        s3.put_object(
            Bucket=bucket,
            Key=key,
            Body=path.read_bytes(),
            ContentType="application/json; charset=utf-8",
            CacheControl="public, max-age=86400",
        )
        built_entries.append((cal, lang, year))
        print(f"uploaded {key}", flush=True)

    existing = fetch_existing_manifest(s3, bucket, "ordo/manifest.json")
    merged = merge_manifest(existing, built_entries, local_manifest["rules_version"])
    s3.put_object(
        Bucket=bucket,
        Key="ordo/manifest.json",
        Body=(json.dumps(merged, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        ContentType="application/json; charset=utf-8",
        CacheControl="public, max-age=600",
    )
    print(f"uploaded ordo/manifest.json ({len(built_entries)} year files)")


if __name__ == "__main__":
    main()
