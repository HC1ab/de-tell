#!/bin/sh
# 버킷이 없으면 만든다. 이미 있으면 성공으로 끝낸다 (docker compose up을 다시 해도 실패하지 않게).
set -u
out=$(echo "s3.bucket.create -name ${S3_BUCKET}" | weed shell -master=seaweedfs:9333 2>&1)
code=$?
echo "$out"
case "$out" in
  *"already exists"*) exit 0 ;;
esac
case "$out" in
  *"error"*) exit 1 ;;
esac
exit "$code"
