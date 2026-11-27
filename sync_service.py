#!/usr/bin/python3
"""Keep authorized group caches current without invoking a language model."""
import fcntl
import json
import os
import time
from bridge import ROOT, Store, settings

os.umask(0o077)
data = ROOT / "data"
data.mkdir(mode=0o700, exist_ok=True)
lock = open(data / "sync.lock", "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    raise SystemExit(0)

while True:
    config = settings()
    for group in config["groups"]:
        store = Store()
        try:
            result = store.sync(group)
            print(json.dumps({"event": "synced", "count": result["cached_count"],
                              "added": result["added"], "changed": result["changed"]}), flush=True)
        except Exception:
            # Chat text, auth headers and exception repr must never enter daemon logs.
            print('{"event":"sync_failed","retry":"next_interval"}', flush=True)
        finally:
            store.close()
    time.sleep(max(60, int(config.get("sync_interval_seconds", 300))))
