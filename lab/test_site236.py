import tempfile
import unittest
from pathlib import Path
from shutil import copyfile

from lab.site236 import ROOT, check, create, plan


class IndependentSites(unittest.TestCase):
    def test_two_schools(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root/"lab").mkdir()
            for path in ("compose.yaml", "lab/create_env.py"):
                copyfile(ROOT/path, root/path)
            west = create("west", 1, root)
            east = create("east", 2, root)
            self.assertNotEqual(check("west", 1, root), check("east", 2, root))
            source = (root/"compose.yaml").read_text("utf8")
            def resources(name, slot):
                cfg = plan(name, slot, source)
                return ({v["name"] for group in ("volumes", "networks") for v in cfg[group].values()}
                        | {p for s in cfg["services"].values() for p in s.get("ports", [])})
            self.assertTrue(resources("west", 1).isdisjoint(resources("east", 2)))
            with self.assertRaises(FileExistsError):
                create("west", 3, root)
            with self.assertRaises(ValueError):
                create("north", 1, root)
            with self.assertRaises(ValueError):
                check("west", 2, root)
            copyfile(east/"compose.env", west/"compose.env")
            with self.assertRaises(ValueError):
                check("west", 1, root)
            (east/"compose.json").write_text("{}")
            with self.assertRaises(ValueError):
                check("east", 2, root)

    def test_reject_unsafe(self):
        source = (ROOT/"compose.yaml").read_text("utf8")
        for code, slot in (("../a", 0), ("zhixing_campus", 0), ("east", -1), ("east", 1000)):
            with self.assertRaises(ValueError):
                plan(code, slot, source)
        for old, new in (("primary: {}", "primary: {external: true}"),
                         ("hostname: web1","network_mode: host"),
                         ("primary:/var/lib/mysql", "./shared:/var/lib/mysql")):
            with self.assertRaises(ValueError):
                plan("west", 1, source.replace(old, new))


if __name__ == "__main__":
    unittest.main()
