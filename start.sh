#!/bin/bash
# Run the API and nginx together. If either one stops, stop the container, so
# Docker restarts both.

trap 'kill $(jobs -p) 2>/dev/null; wait; exit 0' TERM INT

cd /app/backend
uvicorn app.main:app --host 127.0.0.1 --port 8001 --no-access-log &
nginx -g 'daemon off;' &

wait -n
kill $(jobs -p) 2>/dev/null
wait
exit 1
