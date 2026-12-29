# Third-party licenses and notices

This inventory records the third-party components used by the public CampusMind source tree. Versions are taken from the checked-in build manifests. A dependency is listed here for traceability only. The corresponding license text remains with the dependency or in the repository when redistribution requires it.

## Java and Spring build (`pom.xml`)

| Component family | Pinned version / source | License family |
|---|---|---|
| Spring Boot starters, Spring Security, Jackson, Micrometer | Spring Boot dependency management `3.3.13` | Apache-2.0 |
| WebAuthn4J | `0.28.5.RELEASE` | Apache-2.0 |
| MyBatis-Plus | `3.5.9` | Apache-2.0 |
| Dynamic Datasource | `4.3.1` | Apache-2.0 |
| Bucket4j | `8.10.1` | Apache-2.0 |
| Redisson | `3.37.0` | Apache-2.0 |
| Log4j 2 | managed by Spring Boot | Apache-2.0 |
| H2 database | managed runtime dependency | EPL-1.0 / MPL-2.0 dual license |
| MySQL Connector/J | `8.4.0` | GPL-2.0 with FOSS exception |
| RabbitMQ Java client | `5.22.0` | Apache-2.0 |
| Apache POI | `5.3.0` | Apache-2.0 |
| Apache Commons Lang | `3.17.0` | Apache-2.0 |
| Guava | `33.3.1-jre` | Apache-2.0 |
| Neo4j Java Driver | `5.26.0` | Apache-2.0 |
| JUnit 5 and Testcontainers | `5.11.4` and `1.20.6` | EPL-2.0 / MIT |

## Web client (`package.json`)

Vue 3, Vue Router, Pinia, Element Plus, ECharts, Three.js, GSAP, Axios, Tesseract.js, jsQR, qrcode, markdown-it, DOMPurify, lucide-vue-next and vuedraggable are pinned in `package.json` and installed through the lockfile. Their upstream licenses are MIT, Apache-2.0 or BSD-family licenses as declared by each package. The project does not bundle a remote CDN or a runtime package installer. The Chinese Tesseract language package is distributed with the application and remains subject to its upstream Apache-2.0 notice.

## Python service (`ai-service/requirements*.txt`)

FastAPI, Uvicorn, HTTPX, Pika, Neo4j, Prometheus client, Cryptography, pypdf, python-docx, openpyxl, defusedxml, Pillow, NetworkX, NumPy, Redis and xlrd are declared in the runtime requirements. Optional OCR, ONNX, face and TTS packages are isolated in `requirements-optional.txt`. Each package keeps its upstream license metadata in the installed environment. The project uses no vendored binary wheels in source control.

## Android client

The Android source uses platform APIs and the pinned host-test artifacts downloaded by `android/tools/bootstrap.py`. ZXing Core `3.5.3` is Apache-2.0 and its notice is included in `android/ZXing-LICENSE.txt`. The checked-in bootstrap manifest records SHA-256 pins for Android API stubs, R8, apksig, aapt2 and org.json. Tesseract4Android and the bundled language data are documented in the Android OCR notice. No private SDK, signing key, account file or service credential is part of the source export.

## Review and update process

Dependency versions are reviewed from `pom.xml`, `package.json`, the lockfile and the Python requirement files before a release export. License changes or newly introduced packages must update this document and the public notice files in the same change. This inventory is an engineering record, not a substitute for each upstream license text.
