# Stet: multi-stage build
#
#   frontend-builder  builds the React front end
#   claude-code       fetches the Claude Code program, which fills in added words
#   runtime           nginx (port 8080) serves the front end and passes /api/ to
#                     FastAPI (port 8001)

FROM node:22-slim AS frontend-builder

WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm ci --ignore-scripts

COPY frontend/ ./
RUN npm run build

# ------------------------------------------------------------------------------

FROM node:22-slim AS claude-code

RUN npm install --prefix /opt/claude-code @anthropic-ai/claude-code@2.1.351 \
    && cp -L /opt/claude-code/node_modules/.bin/claude /claude

# ------------------------------------------------------------------------------

FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends nginx curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=claude-code /claude /usr/local/bin/claude

COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

COPY nginx.conf /etc/nginx/conf.d/default.conf
RUN rm -f /etc/nginx/sites-enabled/default

COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh

COPY backend/ /app/backend/
COPY --from=frontend-builder /app/frontend/dist /app/frontend/dist

ENV PYTHONUNBUFFERED=1

EXPOSE 8080

CMD ["/app/start.sh"]
