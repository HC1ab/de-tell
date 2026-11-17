#!/bin/sh
# 버킷이 없으면 만든다. 이미 있으면 SeaweedFS가 메시지만 내고 넘어간다.
set -eu
echo "s3.bucket.create -name ${S3_BUCKET}" | weed shell -master=seaweedfs:9333
