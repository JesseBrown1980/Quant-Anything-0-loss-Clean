#!/usr/bin/env bash
set -euo pipefail
mkdir -p source
url=https://archive.org/download/enwiki-20180101/enwiki-20180101-pages-articles.xml.bz2
# Head intentionally closes after 10 GB. All output is checked independently.
set +e
curl --fail --location --connect-timeout 60 --max-time 14400 "$url" | bzip2 -dc | head -c 10000000000 | split -b 500000000 -d -a 2 --filter='gzip -1 -n > "$FILE.gz"' - source/part-
rc=("${PIPESTATUS[@]}")
set -e
test "${rc[2]}" = 0 && test "${rc[3]}" = 0
test "${rc[0]}" = 0 || test "${rc[0]}" = 23 || test "${rc[0]}" = 141

# bzip2 may return 1 on EPIPE when head has consumed the requested prefix.
# Accept only after the exact 20 shard length checks below succeed.
test "${rc[1]}" = 0 || test "${rc[1]}" = 141 || test "${rc[1]}" = 1
test "$(find source -name 'part-*.gz' | wc -l)" -eq 20
for i in $(seq -w 0 19); do
  f="source/part-$i.gz"
  test "$(gzip -dc "$f" | wc -c)" -eq 500000000
  hash=$(gzip -dc "$f" | sha256sum | cut -d' ' -f1)
  echo "$i|$hash|500000000" >> source/SHARDS.hbp
done
sha=$(gzip -dc source/part-*.gz | sha256sum | cut -d' ' -f1)
historical=DIFFERENT
if [ "$sha" = 14a033c63a5d03eecdc205e8f7875ece7985a4d278877b0214980d5b3d675f52 ]; then historical=MATCH; fi
echo "$sha" > source/FULL.sha256
echo "SOURCE|url=$url|bytes=10000000000|sha256=$sha|historical=$historical|shards=20" | tee source/SOURCE.hbp
(cd source && sha256sum SHARDS.hbp FULL.sha256 SOURCE.hbp > MANIFEST.sha256)
