# web/

The Moch-E SPA: Vite + React 18 + TypeScript (strict) + Tailwind v4, with
Amplify Auth (Cognito) and all API access through `@moch-e/sdk`.

- Internal code map: [`src/README.md`](src/README.md)
- Build / run / deploy / test: [`../README.md`](../README.md)
- `public/config.js`: runtime config (public dev values; the Docker
  entrypoint regenerates it from env vars in container hosting)
- `Dockerfile` + `nginx.conf` + `docker-entrypoint.sh`: container packaging
  (Railway or any container host)
