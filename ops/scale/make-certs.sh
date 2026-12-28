#!/bin/sh
# A private certificate authority for this setup only, and one certificate for each database. Made once.
set -eu
[ -f /ca/ca.crt ] && exit 0
cd /tmp
openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj "/CN=haanji-scale CA" \
  -addext "keyUsage=critical,keyCertSign,cRLSign" -keyout ca.key -out ca.crt 2>/dev/null
for pair in records:records-db:70:70 bank:bank-db:70:70 valkey:valkey:999:1000; do
  dir=$(echo "$pair" | cut -d: -f1); host=$(echo "$pair" | cut -d: -f2); own=$(echo "$pair" | cut -d: -f3-)
  openssl req -newkey rsa:3072 -nodes -subj "/CN=$host" -keyout "/$dir/server.key" -out s.csr 2>/dev/null
  printf 'subjectAltName=DNS:%s\nbasicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid\n' "$host" > ext
  openssl x509 -req -in s.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -extfile ext -out "/$dir/server.crt" 2>/dev/null
  chown "$own" "/$dir/server.key" "/$dir/server.crt"; chmod 600 "/$dir/server.key"; chmod 644 "/$dir/server.crt"
done
cp ca.crt /ca/ca.crt; chmod 644 /ca/ca.crt; rm -f ca.key       # nobody can sign another one later
