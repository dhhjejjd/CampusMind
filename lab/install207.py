"""Fresh installation and replay on disposable MySQL 8.4 instances only."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf8")


@contextmanager
def disposable(base):
    token = "cm207" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix=token) as temp:
        process = None
        if base:
            if os.name != "nt":
                raise RuntimeError("Native mode requires Windows shared memory")
            server = [base / "bin/mysqld.exe", "--no-defaults", "--basedir=" + str(base),
                      "--datadir=" + temp, "--skip-networking", "--mysqlx=OFF", "--skip-log-bin"]
            sp.run([*server, "--initialize-insecure"], cwd=temp, check=True, timeout=120)
            process = sp.Popen([*server, "--shared-memory", "--shared-memory-base-name=" + token], cwd=temp)
            client = [base / "bin/mysql.exe", "--no-defaults", "--no-login-paths", "--protocol=MEMORY",
                      "--shared-memory-base-name=" + token]
        else:
            container = sp.check_output([
                "docker", "run", "--rm", "-d", "--network", "none", "--name", token,
                "-e", "MYSQL_ALLOW_EMPTY_PASSWORD=yes", "mysql:8.4", "--mysqlx=OFF"
            ], text=True).strip()
            client = ["docker", "exec", "-i", container, "mysql", "--no-defaults", "--protocol=socket"]

        def sql(stmt):
            cmd = [*client, "-uroot", "--batch", "--skip-column-names", "--default-character-set=utf8mb4"]
            result = sp.run(cmd, input=stmt.encode(), cwd=temp, capture_output=True, timeout=90)
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace")[-600:])
            return result.stdout.decode().strip()

        try:
            for _ in range(100):
                try:
                    # Avoid the temporary server during Docker initialization.
                    if not base and sp.check_output(["docker", "exec", container, "cat", "/proc/1/comm"]).strip() != b"mysqld":
                        time.sleep(1)
                        continue
                    version = sql("SELECT VERSION()")
                    break
                except RuntimeError:
                    time.sleep(1)
            else:
                raise RuntimeError("Disposable instance failed to start")
            if not version.startswith("8.4."):
                raise RuntimeError("Expected MySQL 8.4")
            print("Disposable MySQL", version, flush=True)
            yield sql
        finally:
            if process:
                try:
                    sql("SHUTDOWN")
                    process.wait(timeout=30)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        process.wait(timeout=20)
            else:
                sp.run(["docker", "stop", container], check=True, stdout=sp.DEVNULL, timeout=40)


def tables(script):
    return set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)", script, re.I))


def validate(sql):
    init = read("init.sql")
    scripts = re.findall(r"^\s*lab/compose-mysql\.sh campus < (\S+\.sql)", read("lab/deploy.sh"), re.M)
    # No dataset seeders. Test the actual ordered schema statements, including the venue migration.
    scripts = [p for p in scripts if p not in {"lab/align-venue-titles.sql", "lab/venue-showcase.sql"}]
    required = set()
    for name in ("assistant-preference", "assistant-todo", "assistant-alerts", "study-help", "devices", "student-chat"):
        source = "lab/" + name + ".sql"
        if source not in scripts:
            raise ValueError("Missing migration " + source)
        required.update(tables(read(source)))
    expected = tables(init) | required
    if required - tables(init):
        raise ValueError("Bootstrap incomplete")

    def signature(db):
        return sql(f"""SELECT table_name,column_name,column_type,is_nullable,COALESCE(column_default,'NULL'),extra
          FROM information_schema.columns WHERE table_schema='{db}' ORDER BY table_name,ordinal_position;
          SELECT table_name,index_name,non_unique,seq_in_index,column_name FROM information_schema.statistics
          WHERE table_schema='{db}' ORDER BY table_name,index_name,seq_in_index;
          SELECT table_name,column_name,referenced_table_name,referenced_column_name
          FROM information_schema.key_column_usage WHERE table_schema='{db}' AND referenced_table_name IS NOT NULL
          ORDER BY table_name,column_name;""")

    def snapshot(db):
        return sql(f"""USE {db};
          SELECT * FROM identities ORDER BY uid; SELECT * FROM events ORDER BY id; SELECT * FROM tickets ORDER BY id;
          SELECT * FROM assistant_alert ORDER BY owner_uid;
          SELECT * FROM study_request ORDER BY id;""")

    reference = None
    for db in ("campus", "previous", "interrupted"):
        # Reconstruct an older subset without modifying any existing database.
        old = db != "campus"
        text = init.replace("CREATE DATABASE campus ", f"CREATE DATABASE {db} ").replace("USE campus;", f"USE {db};")
        if old:
            absent = required - {"assistant_alert", "study_request"}
            text = re.sub(r"CREATE TABLE IF NOT EXISTS (\w+)\s*\([^;]+;", lambda m: "" if m[1] in absent else m[0], text)
        sql(text)
        if old:
            missing = required - set(sql(f"SHOW TABLES FROM {db}").split())
            if missing != absent:
                raise ValueError("Incomplete legacy fixture")
        elif set(sql("SHOW TABLES FROM campus").split()) != expected:
            raise ValueError("Unexpected initial schema")
        sql(f"""USE {db};
          INSERT INTO identities(uid,pw,recovery,base_role,display_name,status)
          VALUES('fixture207',SHA2(RANDOM_BYTES(32),256),SHA2(RANDOM_BYTES(32),256),'student','资料保留样例','active');
          INSERT INTO assistant_alert VALUES('fixture207',15,'study',1,9,1,0,7);
          INSERT INTO study_request(id,student,topic,channel,created,expires)
          VALUES('study207','fixture207','高等数学','local',1,2);""")
        before = snapshot(db)
        if db == "interrupted":
            # Simulate interruption between committed DDL statements, then replay from the top.
            for source in scripts[:scripts.index("lab/study-help.sql")]:
                sql(f"USE {db};\n" + read(source))
            if snapshot(db) != before or sql(f"SHOW TABLES FROM {db} LIKE 'study_hint'"):
                raise ValueError("Unexpected partial migration state")
        for step in (1, 2):
            for source in scripts:
                sql(f"USE {db};\n" + read(source))
            names = set(sql(f"SHOW TABLES FROM {db}").split())
            if names != expected or snapshot(db) != before:
                raise ValueError(f"Schema or records changed unexpectedly {names ^ expected}")
            current = signature(db)
            if reference is None:
                reference = current
            elif current != reference:
                raise ValueError("Schema drift in columns, indexes or references")
            print("PASS", db, "migration", step, len(names), "tables, preserved identities/events/tickets/alerts/study")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--docker", action="store_true")
    mode.add_argument("--windows-base", type=Path)
    args = parser.parse_args()
    with disposable(args.windows_base.resolve() if args.windows_base else None) as run:
        validate(run)
