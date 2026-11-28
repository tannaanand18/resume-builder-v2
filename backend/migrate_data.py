"""Copy all application tables from Railway MySQL to Aiven MySQL safely.

Usage:
    export RAILWAY_URL="mysql://root:...@host:port/railway"
    export AIVEN_URL="mysql://avnadmin:...@host:port/defaultdb?ssl-mode=REQUIRED"
    python backend/migrate_data.py
"""

from getpass import getpass
import os
from urllib.parse import parse_qsl, unquote, urlsplit

import pymysql


TABLES_IN_ORDER = [
    "users",
    "resumes",
    "education",
    "experience",
    "skills",
    "projects",
    "certifications",
]


def _parse_mysql_url(raw_url: str, force_ssl: bool = False) -> dict:
    url = raw_url.strip()
    if url.startswith("mysql+pymysql://"):
        url = "mysql://" + url[len("mysql+pymysql://"):]
    parts = urlsplit(url)
    if parts.scheme != "mysql" or not parts.hostname:
        raise ValueError("Invalid MySQL URL format")

    query = {k.lower(): v for k, v in parse_qsl(parts.query, keep_blank_values=True)}
    ssl_mode = query.get("ssl-mode", query.get("sslmode", "")).upper()
    use_ssl = force_ssl or "aivencloud.com" in parts.hostname or ssl_mode in {"REQUIRED", "VERIFY_CA", "VERIFY_IDENTITY"}

    kwargs = {
        "host": parts.hostname,
        "port": parts.port or 3306,
        "user": unquote(parts.username or ""),
        "password": unquote(parts.password or ""),
        "database": parts.path.lstrip("/"),
        "charset": "utf8mb4",
        "connect_timeout": 15,
        "autocommit": False,
    }
    if use_ssl:
        ca_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ca.pem")
        if os.path.exists(ca_path):
            kwargs["ssl"] = {"ca": ca_path}
        else:
            kwargs["ssl"] = {"check_hostname": False}
    return kwargs


def _get_url(env_names: tuple[str, ...], prompt_label: str) -> str:
    for name in env_names:
        val = os.getenv(name, "").strip()
        if val:
            return val
    return getpass(f"Enter {prompt_label}: ").strip()


def _get_columns(cursor, table: str) -> list[str]:
    cursor.execute(f"SHOW COLUMNS FROM `{table}`")
    return [row[0] for row in cursor.fetchall()]


def main():
    railway_url = _get_url(("RAILWAY_URL", "SOURCE_DATABASE_URL"), "RAILWAY_URL")
    aiven_url = _get_url(("AIVEN_URL", "TARGET_DATABASE_URL"), "AIVEN_URL")

    src = pymysql.connect(**_parse_mysql_url(railway_url, force_ssl=False))
    dst = pymysql.connect(**_parse_mysql_url(aiven_url, force_ssl=True))

    try:
        src_cur = src.cursor()
        dst_cur = dst.cursor()

        dst_cur.execute("SET FOREIGN_KEY_CHECKS = 0")
        for table in reversed(TABLES_IN_ORDER):
            dst_cur.execute(f"DELETE FROM `{table}`")

        source_counts = {}
        for table in TABLES_IN_ORDER:
            src_cols = _get_columns(src_cur, table)
            dst_cols = set(_get_columns(dst_cur, table))
            common_cols = [col for col in src_cols if col in dst_cols]
            if not common_cols:
                raise RuntimeError(f"No common columns found for table {table}")

            col_list = ", ".join(f"`{c}`" for c in common_cols)
            src_cur.execute(f"SELECT {col_list} FROM `{table}` ORDER BY `id`")
            rows = src_cur.fetchall()
            source_counts[table] = len(rows)

            if rows:
                placeholders = ", ".join(["%s"] * len(common_cols))
                insert_sql = f"INSERT INTO `{table}` ({col_list}) VALUES ({placeholders})"
                dst_cur.executemany(insert_sql, rows)

            dst_cur.execute(f"SELECT COALESCE(MAX(`id`), 0) + 1 FROM `{table}`")
            next_id = int(dst_cur.fetchone()[0])
            dst_cur.execute(f"ALTER TABLE `{table}` AUTO_INCREMENT = {next_id}")
            print(f"Copied {table}: {len(rows)} rows")

        dst_cur.execute("SET FOREIGN_KEY_CHECKS = 1")
        dst.commit()

        print("\nVerification (Source vs Target):")
        mismatch = False
        for table in TABLES_IN_ORDER:
            dst_cur.execute(f"SELECT COUNT(*) FROM `{table}`")
            dst_count = int(dst_cur.fetchone()[0])
            src_count = source_counts[table]
            status = "OK" if dst_count == src_count else "MISMATCH"
            if dst_count != src_count:
                mismatch = True
            print(f"  {table:<15} source={src_count:<5} target={dst_count:<5} [{status}]")

        if mismatch:
            raise RuntimeError("Row count mismatch detected after migration")
        print("\nMigration completed and verified successfully.")
    except Exception:
        dst.rollback()
        raise
    finally:
        src.close()
        dst.close()


if __name__ == "__main__":
    main()
