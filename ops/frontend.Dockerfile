# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS ui
WORKDIR /build
COPY package.json package-lock.json build-ui.cjs ./
COPY ui ./ui
COPY src/main/webapp/assets ./src/main/webapp/assets
RUN --mount=type=cache,target=/root/.npm npm ci && npm run build
FROM nginxinc/nginx-unprivileged:1.28-alpine
COPY --from=ui /build/src/main/webapp/assets/ /usr/share/nginx/html/assets/
COPY --from=ui /build/src/main/webapp/*.js /usr/share/nginx/html/
COPY --from=ui /build/src/main/webapp/ui-dist/ /usr/share/nginx/html/ui-dist/
COPY src/main/webapp/*.html /usr/share/nginx/html/
COPY --from=ui /build/src/main/webapp/index.html /usr/share/nginx/html/index.html
COPY ops/frontend.conf /etc/nginx/conf.d/default.conf
USER 101
HEALTHCHECK --interval=5s --timeout=3s --start-period=5s CMD wget -q --spider http://127.0.0.1:8080/index.html || exit 1
