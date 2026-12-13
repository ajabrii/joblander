FROM node:22-bookworm-slim AS page
WORKDIR /app/dashboard
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY dashboard/ ./
RUN npm run build

FROM node:22-bookworm-slim AS claude
ARG CLAUDE_VERSION=latest
RUN npm install -g --no-fund --no-audit @anthropic-ai/claude-code@${CLAUDE_VERSION}

FROM python:3.13-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-dejavu fonts-liberation \
 && rm -rf /var/lib/apt/lists/*
COPY --from=claude /usr/local/bin/node /usr/local/bin/node
COPY --from=claude /usr/local/lib/node_modules/@anthropic-ai /usr/local/lib/node_modules/@anthropic-ai
RUN pkg=/usr/local/lib/node_modules/@anthropic-ai/claude-code \
 && ln -s "$pkg/$(node -p "require('$pkg/package.json').bin.claude")" /usr/local/bin/claude \
 && claude --version

WORKDIR /app
COPY joblander/ joblander/
COPY config.example.json profile.example.json ./
COPY --from=page /app/dashboard/dist dashboard/dist

RUN useradd --create-home --uid 1000 app && mkdir /data && chown app /data
USER app
ENV JOBLANDER_HOME=/data JOBLANDER_BIND=0.0.0.0 JOBLANDER_HEADLESS=1 PYTHONUNBUFFERED=1 DISABLE_AUTOUPDATER=1
VOLUME /data
EXPOSE 8765
# 401 means it is up and asking for the password
HEALTHCHECK --interval=60s --timeout=10s CMD python -c "import socket; s=socket.create_connection(('127.0.0.1',8765),5); s.sendall(b'GET / HTTP/1.0\r\n\r\n'); raise SystemExit(b' 401 ' not in s.recv(64))"
CMD ["python", "-m", "joblander", "serve"]
