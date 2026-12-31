"""Allow a bounded CI retry only for an unambiguous Maven Central transfer failure."""
from pathlib import Path
import re
import sys


# Maven emits these explanatory lines alongside the actual transfer errors.
CONTEXT = re.compile(
    r"^(?:$|BUILD FAILURE$|-> \[Help \d+\]$|\[Help \d+\] https?://|To see the full stack trace|"
    r"Re-run Maven using the -X switch|For more information about the errors|"
    r"dependency: \S+(?: \(\w+\))?$|Failed to execute goal on project \S+: Could not resolve dependencies "
    r"for project \S+:?$|Plugin \S+ or one of its dependencies could not be resolved:$)", re.I)
TRANSFER = re.compile(
    r"Could not transfer (?:artifact|metadata) .+? from/to central(?: \([^)]+\))?: "
    r".*?(?:HTTP Status|status code): (\d{3})\b", re.I)


def retryable(lines, job):
    found = False
    for raw in lines:
        line = raw.strip()
        if re.search(r"Running campus\.CampusStackIT|Tests run: .*(Failures|Errors|Skipped): [1-9]"
                     r"|Missing current (surefire|failsafe) reports|Missing or duplicate |Expected JDK 21"
                     r"|Invalid, skipped or failed tests|COMPILATION ERROR"
                     r"|Assertion(Failed)?Error|^Traceback |^[\w.]+(?:Error|Exception|Expired):", line):
            return False
        if not line.startswith(("[ERROR]", "[FATAL]")):
            continue
        message = line[7:].strip()
        if CONTEXT.match(message):
            continue
        # Unknown or mixed causes must stop even if an earlier line was retryable.
        transfer = TRANSFER.search(message)
        if not transfer or message.lower().count("could not transfer") != 1:
            return False
        status = int(transfer[1])
        if status != 429 and not (job == "checks" and 500 <= status < 600):
            return False
        found = True
    return found


if __name__ == "__main__":
    job, log = sys.argv[1:]
    with Path(log).open(encoding="utf-8", errors="replace") as stream:
        raise SystemExit(0 if job in ("checks", "integration") and retryable(stream, job) else 1)
