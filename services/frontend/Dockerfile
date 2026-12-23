# Downloads the official Keycloak library for browsers
FROM node:22-alpine AS vendor
WORKDIR /vendor
RUN npm pack keycloak-js@26.2.5 && tar -xzf keycloak-js-*.tgz

FROM nginxinc/nginx-unprivileged:1.29-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY public/ /usr/share/nginx/html/
COPY --from=vendor /vendor/package/lib/*.js /usr/share/nginx/html/vendor/
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=5s --start-period=5s --retries=3 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/health"]
