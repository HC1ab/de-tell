#!/bin/sh
# SeaweedFS 단일 노드 + S3 게이트웨이. 접근 키는 환경 변수로 받아 설정 파일을 만든다.
set -eu

cat > /tmp/s3.json <<JSON
{
  "identities": [
    {
      "name": "detell",
      "credentials": [{ "accessKey": "${S3_ACCESS_KEY}", "secretKey": "${S3_SECRET_KEY}" }],
      "actions": ["Admin", "Read", "Write", "List", "Tagging"]
    }
  ]
}
JSON

exec weed server -dir=/data -ip.bind=0.0.0.0 -s3 -s3.port=8333 -s3.config=/tmp/s3.json
