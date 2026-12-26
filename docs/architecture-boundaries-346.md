# Architecture boundaries

This batch makes the Java delivery graph explicit. The source tree uses small package seams for access, booking, catalog, event, infrastructure, schedule, study, venue, and web handlers.

## Dependency rules

- `campus.infra` contains deployment adapters, JDBC helpers, runtime settings, cache and relay ports. It has no dependency on business or web packages.
- `campus.access`, `campus.booking`, `campus.catalog`, `campus.event`, `campus.schedule`, `campus.study`, and `campus.venue` depend on infrastructure through explicit interfaces and helpers.
- `campus.web` is the HTTP composition layer. `campus.Api` remains a compatibility facade for older handlers and tests.
- Relay work is injected through `EventCache` and `RelayTasks`, so transport code does not import event or venue implementations.

## Verification

The checked source and compiled classes are scanned by `lab/architecture_check.py`. It parses explicit imports, static imports, qualified references, and class files from `jdeps`. A pass requires zero wildcard imports, zero infrastructure upward references, zero unauthorized infrastructure inbound edges, and zero package SCCs.

The batch was verified locally with the architecture unit tests, Maven package and test, front-end type checking and production build, candidate-source tests, and the isolated dual-Tomcat/H2 HTTP acceptance suite. `VenueGraphTest` remains environment-gated when Neo4j is unavailable.

The checks do not prove reflection-only dependencies, production capacity, a real device, a real institution, or human pilot outcomes. Those remain separate acceptance items.
