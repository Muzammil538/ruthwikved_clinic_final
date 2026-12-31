#!/usr/bin/env bash
# Keeps uploaded photos on the persistent disk, then starts the site.
set -e
if [ -n "$DATA_DIR" ]; then
  mkdir -p "$DATA_DIR/images" "$DATA_DIR/uploads"
  if [ ! -L static/images ]; then
    cp -rn static/images/. "$DATA_DIR/images/" || true
    rm -rf static/images
    ln -s "$DATA_DIR/images" static/images
  fi
fi
# Keep AyurAura Hub uploads on the disk too
if [ -n "$DATA_DIR" ] && [ ! -L static/hub ]; then
  mkdir -p "$DATA_DIR/hub"
  if [ -d static/hub ]; then cp -rn static/hub/. "$DATA_DIR/hub/"; rm -rf static/hub; fi
  ln -s "$DATA_DIR/hub" static/hub
fi
exec gunicorn app:app --workers 1 --threads 8 --timeout 120 --bind 0.0.0.0:${PORT:-10000}
