#!/bin/sh
# Build docs/preview.html: the first screen with today's numbers baked in. No server needed.
set -e
cd "$(dirname "$0")/.."
PYTHONPATH=python python3 -m packlist data/crunchco --json > data/today.json
python3 - <<'PY'
page = open("web/index.html", encoding="utf-8").read()
data = open("data/today.json", encoding="utf-8").read().replace("</", "<\\/")
open("docs/preview.html", "w", encoding="utf-8").write(page.replace("<script>\n", "<script>window.PACKLIST=" + data + "</script>\n<script>\n", 1))
PY
echo docs/preview.html
