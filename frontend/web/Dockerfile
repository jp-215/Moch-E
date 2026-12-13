# Build from the repository root (workspace deps):
#   docker build -f frontend/web/Dockerfile -t moche-web .
FROM node:22-alpine AS build
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@9.15.9 --activate
COPY pnpm-workspace.yaml package.json pnpm-lock.yaml ./
COPY frontend/sdk/package.json frontend/sdk/package.json
COPY frontend/web/package.json frontend/web/package.json
RUN pnpm install --frozen-lockfile
COPY backend/openapi backend/openapi
COPY frontend/sdk frontend/sdk
COPY frontend/web frontend/web
RUN pnpm --filter @moch-e/web build

FROM nginx:1.27-alpine
COPY frontend/web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/frontend/web/dist /usr/share/nginx/html
COPY frontend/web/docker-entrypoint.sh /docker-entrypoint.d/40-moche-config.sh
RUN chmod +x /docker-entrypoint.d/40-moche-config.sh
EXPOSE 80
