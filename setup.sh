#!/bin/sh
# One command: build the SCO image with Pack or Chase inside, start it, wait until the API answers.
set -e
cd "$(dirname "$0")"
command -v docker >/dev/null || { echo "Docker is required."; exit 1; }
docker compose up -d --build
printf "Waiting for the first screen"
for i in $(seq 1 90); do
  if curl -fs -o /dev/null http://localhost:52773/packlist/api/openapi.json; then
    echo; echo "Ready: http://localhost:52773/packlist/index.html"
    echo "API docs: http://localhost:52773/packlist/docs.html"
    exit 0
  fi
  printf "."; sleep 2
done
echo; echo "The API did not answer after 3 minutes. Look at: docker compose logs sco"; exit 1
