# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS ui
WORKDIR /ui
COPY package.json package-lock.json build-ui.cjs ./
COPY ui ./ui
RUN --mount=type=cache,target=/root/.npm npm ci && mkdir -p src/main/webapp/assets && npm run build
FROM maven:3.9.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
COPY src src
COPY lab/central205.xml /tmp/central205.xml
COPY --from=ui /ui/src/main/webapp/ src/main/webapp/
# Central occasionally returns 429 in shared CI. Use the repository's
# read-only mirror and retry transient transport failures before failing.
# Keep retries bounded and only retry transport/rate-limit failures. A broken
# pom or compiler error must fail immediately instead of consuming CI time.
RUN --mount=type=cache,target=/root/.m2 \
    set -eu; log=/tmp/campus-maven.log; ok=0; \
    for delay in 0 5 15; do \
      sleep "$delay"; : > "$log"; \
      if timeout --signal=TERM 900s mvn -B -s /tmp/central205.xml -DskipTests package >"$log" 2>&1; then cat "$log"; ok=1; break; fi; \
      if ! grep -Eiq 'HTTP Status: (429|5[0-9][0-9])|status code: (429|5[0-9][0-9])|timed out|Connection reset|Could not transfer artifact' "$log"; then \
        echo 'Maven build failed for a non-transient reason'; tail -n 80 "$log"; exit 1; \
      fi; \
      echo "Transient Maven failure, bounded retry after ${delay}s"; \
    done; \
    test "$ok" = 1 || { echo 'Maven dependency/build retries exhausted'; tail -n 80 "$log"; exit 1; }; \
    test -s target/ROOT.war || { echo 'Build reported success but target/ROOT.war is missing'; exit 1; }
FROM tomcat:10.1.34-jdk21
COPY ops/ConfigureTomcat.java /tmp/ConfigureTomcat.java
RUN java /tmp/ConfigureTomcat.java /usr/local/tomcat/conf/server.xml && rm /tmp/ConfigureTomcat.java
ENV JAVA_TOOL_OPTIONS="-Dsun.rmi.transport.tcp.responseTimeout=3000 -Dsun.rmi.transport.connectionTimeout=3000 -Dsun.rmi.transport.tcp.handshakeTimeout=3000 -XX:MaxRAMPercentage=65.0 -XX:InitialRAMPercentage=40.0 -XX:+UseG1GC -XX:MaxGCPauseMillis=100"
COPY --from=build /build/target/ROOT.war /tmp/app.war
RUN mkdir -p /usr/local/tomcat/webapps/ROOT && cd /usr/local/tomcat/webapps/ROOT && jar xf /tmp/app.war

RUN groupadd -g 10001 campus && useradd -u 10001 -g campus -M campus && rm /tmp/app.war && chown -R campus:campus logs temp work
USER 10001:10001
HEALTHCHECK --interval=2s --timeout=3s --start-period=15s CMD bash -c 'exec 3<>/dev/tcp/127.0.0.1/8080; printf "GET /api/board HTTP/1.0\r\nHost: localhost\r\n\r\n" >&3; read -r status <&3; [[ "$status" == *" 200 "* ]]'
