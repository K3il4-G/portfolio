"""Run one SQL file from ./sql and print the cost (usage: python run_sql.py 01_build_requests.sql)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "common"))
from bq import get_client  # noqa: E402

job = get_client().query((HERE / "sql" / sys.argv[1]).read_text(encoding="utf-8"))
job.result()
print(f"{sys.argv[1]}: done, {job.total_bytes_processed / 1e9:.2f} GB scanned")
