FROM node:22-alpine AS ui
WORKDIR /ui
COPY package.json package-lock.json build-ui.cjs ./
COPY ui ./ui
RUN npm ci && mkdir -p src/main/webapp/assets && npm run build
FROM maven:3.9.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY pom.xml .
COPY src src
COPY lab/central205.xml /tmp/central205.xml
COPY --from=ui /ui/src/main/webapp/ src/main/webapp/
# Central occasionally returns 429 in shared CI. Use the repository's
# read-only mirror and retry transient transport failures before failing.
RUN for delay in 0 5 15; do sleep "$delay"; mvn -B -s /tmp/central205.xml -DskipTests package && exit 0; done; exit 1
FROM tomcat:10.1.34-jdk17
ENV JAVA_TOOL_OPTIONS="-Dsun.rmi.transport.tcp.responseTimeout=3000 -Dsun.rmi.transport.connectionTimeout=3000 -Dsun.rmi.transport.tcp.handshakeTimeout=3000"
COPY --from=build /build/target/ROOT.war /tmp/app.war
RUN mkdir -p /usr/local/tomcat/webapps/ROOT && cd /usr/local/tomcat/webapps/ROOT && jar xf /tmp/app.war

RUN groupadd -g 10001 campus && useradd -u 10001 -g campus -M campus && rm /tmp/app.war && chown -R campus:campus logs temp work
USER 10001:10001
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s CMD bash -c 'exec 3<>/dev/tcp/127.0.0.1/8080; printf "GET /api/accounts HTTP/1.0\r\nHost: localhost\r\n\r\n" >&3; read -r status <&3; [[ "$status" == *" 200 "* ]]'
