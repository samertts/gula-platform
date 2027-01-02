# syntax=docker/dockerfile:1.7

FROM node:24-alpine AS build
WORKDIR /app

# Install dependencies from the committed npm lockfile for reproducible builds.
# --no-audit/--no-fund keep the install offline-friendly and deterministic.
# The fetch timeouts tolerate slow or rate-limited registries; without them a
# constrained build network fails with EIDLETIMEOUT instead of retrying.
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund \
    --fetch-retries=5 \
    --fetch-retry-mintimeout=20000 \
    --fetch-retry-maxtimeout=120000 \
    --fetch-timeout=600000

COPY . .
RUN npm run build

FROM nginx:1.28-alpine AS runtime

# Run the static server as the unprivileged nginx user where supported.
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=10s --timeout=5s --retries=3 --start-period=5s \
  CMD wget -q --spider http://127.0.0.1:80/ || exit 1

CMD ["nginx", "-g", "daemon off;"]

