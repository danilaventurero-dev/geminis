"""
Setup database from dumps.

Uso:
    # Solo schema (DB vacia)
    py scripts/setup_database.py --schema-only

    # Schema + data completa
    py scripts/setup_database.py --with-data

    # Restore desde dump
    py scripts/setup_database.py --restore db_dumps/full_data.sql
"""
import argparse
import subprocess
import os
import sys

def main():
    parser = argparse.ArgumentParser(description="Setup database")
    parser.add_argument("--schema-only", action="store_true", help="Solo crear schema")
    parser.add_argument("--with-data", action="store_true", help="Schema + data dump")
    parser.add_argument("--restore", help="Restore desde archivo SQL")
    args = parser.parse_args()

    from dotenv import load_dotenv
    load_dotenv()

    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "5432")
    db = os.getenv("DB_NAME", "sports_betting")
    user = os.getenv("DB_USER", "postgres")
    password = os.getenv("DB_PASSWORD", "")

    os.environ["PGPASSWORD"] = password

    # Find psql
    psql = "psql"
    pg_path = r"C:\Program Files\PostgreSQL\13\bin\psql.exe"
    if os.path.exists(pg_path):
        psql = pg_path

    def run_sql(filepath):
        cmd = [psql, "-h", host, "-p", port, "-U", user, "-d", db, "-f", filepath]
        print(f"  Ejecutando: {filepath}")
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"  Error: {result.stderr[:500]}")
        else:
            print(f"  OK")

    if args.schema_only:
        print("Creando schema...")
        run_sql("migrations/schema.sql")
    elif args.with_data:
        print("Creando schema...")
        run_sql("migrations/schema.sql")
        print("Importando data...")
        run_sql("db_dumps/full_data.sql")
    elif args.restore:
        print(f"Restaurando desde {args.restore}...")
        run_sql(args.restore)
    else:
        parser.print_help()

if __name__ == "__main__":
    main()
