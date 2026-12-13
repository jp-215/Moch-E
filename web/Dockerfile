# Build from the repository root (workspace deps):
#   docker build -f web/Dockerfile -t moche-web .
FROM node:22-alpine AS build
WORKDIR /app
RUN corepack enable && corepack prepare pnpm@9.15.9 --activate
COPY pnpm-workspace.yaml package.json pnpm-lock.yaml ./
COPY packages/sdk/package.json packages/sdk/package.json
COPY web/package.json web/package.json
RUN pnpm install --frozen-lockfile
COPY openapi openapi
COPY packages/sdk packages/sdk
COPY web web
RUN pnpm --filter @moch-e/web build

FROM nginx:1.27-alpine
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/web/dist /usr/share/nginx/html
COPY web/docker-entrypoint.sh /docker-entrypoint.d/40-moche-config.sh
RUN chmod +x /docker-entrypoint.d/40-moche-config.sh
EXPOSE 80
