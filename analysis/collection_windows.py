"""When collection was really running: start,end (epoch s) of each stretch with reports at most
5 minutes apart, from the raw shifts.   uv run python analysis/collection_windows.py RAW_DIR [...] > out.csv"""

import csv
import gzip
import sys
from pathlib import Path

GAP = 300
ts = set()
for d in sys.argv[1:]:
    for f in Path(d).glob("*/positions.csv.gz"):
        with gzip.open(f, "rt", encoding="utf-8", newline="") as h:
            ts |= {int(r["ts"]) for r in csv.DictReader(h) if (r.get("ts") or "").isdigit()}
ts = sorted(ts)
start = prev = ts[0]
print("start,end")
for t in ts[1:] + [10**11]:
    if t - prev > GAP:
        print(f"{start},{prev}")
        start = t
    prev = t
