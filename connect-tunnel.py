#!/usr/bin/python3
"""Start the operator's own private tunnel; keep runtime credentials out of argv and logs."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
settings_file = ROOT / "data" / "tunnel.json"
if not settings_file.is_file():
    sys.exit("请先运行 ./install --tunnel。")
settings = json.loads(settings_file.read_text())
env = dict(os.environ, CONTROL_PLANE_API_KEY=settings["runtime_key"])
args = [settings["client"], "runtimes", "connect", "--alias", "wechat-catchup",
        "--profile", "wechat-catchup", "--profile-dir", str(ROOT / "data" / "tunnel-profiles"),
        "--tunnel-id", settings["tunnel_id"], "--mcp-command", str(ROOT / "run-mcp"),
        "--runtime-api-key", "env:CONTROL_PLANE_API_KEY", "--json"]
result = subprocess.run(args, env=env, capture_output=True)
if result.returncode:
    sys.exit("隧道连接失败。请核对隧道 ID、运行权限和 tunnel-client 版本。")
try:
    status = json.loads(result.stdout)
except ValueError:
    sys.exit("tunnel-client 返回格式异常。")
print(json.dumps({k:status.get(k) for k in ("process_running", "ready", "healthy", "runtime_state")}))
