#!/usr/bin/env bash
# Build and publish northlinesupplies.com (Cloudflare Pages project "northline").
#
#   bash website/deploy.sh preview      a preview URL to check on your phone — the live site is untouched
#   bash website/deploy.sh production   the live site (northlinesupplies.com)
#
# Stops at the first problem. Needs wrangler logged in to the Cloudflare account that
# owns "northline" (npx wrangler login).
set -euo pipefail
cd "$(dirname "$0")"
TARGET="${1:-}"
case "$TARGET" in
  preview|production) ;;
  *) echo "usage: bash website/deploy.sh preview|production"; exit 2 ;;
esac

echo "── 1/4  Prices match the price sheet"
python3 ../tools/build_site_catalog.py --check

echo "── 2/4  Install"
npm ci --no-audit --no-fund

echo "── 3/4  Build"
if [ "$TARGET" = production ]; then
  npm run build                                   # → public/ (what deploy_restart.sh also publishes)
  OUT=public; BRANCH=main
else
  VITE_CARD_MODE=demo npx vite build --outDir .preview-dist --emptyOutDir
  OUT=.preview-dist; BRANCH=redesign-preview
fi
[ -f "$OUT/coa/index.html" ] || { echo "STOPPED: $OUT/coa/index.html missing — the QR codes on every vial point there"; exit 1; }

echo "── 4/4  Publish ($TARGET)"
npx --yes wrangler pages deploy "$OUT" --project-name northline --branch "$BRANCH" --commit-dirty=true
if [ "$TARGET" = production ]; then
  echo "Done. Commit website/public/ with the source so the repo matches what is live."
fi
