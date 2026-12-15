"""Read resolved Compose JSON from stdin. Never print configuration or credentials."""
import json
import sys


def check(services):
    for client, server in (("web1", "eligibility"), ("web2", "eligibility"), ("eligibility", "primary")):
        if services[client]["depends_on"][server]["condition"] != "service_healthy":
            raise ValueError(f"{client} must wait for healthy {server}")
    probe = services["eligibility"]["healthcheck"]["test"]
    if not all("/dev/tcp/127.0.0.1/" + port in probe[-1] for port in ("1099", "1100")):
        raise ValueError("Check both registry and rules service listeners")


if __name__ == "__main__":
    check(json.load(sys.stdin)["services"])
    print("PASS database, eligibility and dual-node startup dependency chain")
