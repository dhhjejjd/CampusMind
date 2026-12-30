"""Create a single immutable manifest or verify the committed one."""
import argparse
from external_protocol import HERE, manifest, pretty, sha256_hex, verify_freeze


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        data = pretty(manifest())
        with (HERE / "freeze.json").open("xb") as f:
            f.write(data)
        with (HERE / "external_pins.py").open("x", encoding="ascii", newline="\n") as f:
            f.write(f'FREEZE_SHA256 = "{sha256_hex(data)}"\n')
    print("PASS freezeSha256", verify_freeze())


if __name__ == "__main__":
    main()
