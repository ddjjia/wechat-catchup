"""Offline clean-checkout checks; never register a real launch agent or tunnel."""
import json
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="wechat install ") as scratch:
    repo = Path(scratch).resolve() / "wechat-catchup"
    repo.mkdir()
    for name in ("wechat-catchup", "bridge.py", "mcp_server.py", "reading.py",
                 "reading-card.html", "connect-tunnel.py", "sync_service.py", "install", "run-mcp"):
        shutil.copy2(ROOT / name, repo / name)

    def run(*args, **options):
        return subprocess.run(args, cwd=repo, check=True, capture_output=True, text=True, **options)

    run("./install")
    config = repo / "config.json"
    assert json.loads(config.read_text())["groups"] == []
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    for service in ("sync", "tunnel"):
        plist = repo / "data" / "launchagents" / f"local.wechat-catchup.{service}.plist"
        settings = plistlib.loads(plist.read_bytes())
        assert Path(settings["WorkingDirectory"]) == repo
        assert Path(settings["ProgramArguments"][-1]).is_file()

    config.write_text(json.dumps({"groups": ["测试群"], "sync_interval_seconds": 300}))
    run("./install")
    assert json.loads(config.read_text())["groups"] == ["测试群"]

    calls = [
        {"id": 1, "jsonrpc": "2.0", "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"id": 2, "jsonrpc": "2.0", "method": "tools/list"},
    ]
    wire = "".join(json.dumps(call) + "\n" for call in calls)
    hello, tools = [json.loads(line)["result"] for line in run("./run-mcp", input=wire).stdout.splitlines()]
    assert hello["serverInfo"]["name"] == "wechat-catchup"
    names = {tool["name"] for tool in tools["tools"]}
    assert {"next_reading", "authorize_group", "mark_reading_read"} <= names

    fake = repo / "test tunnel client"
    fake.write_text(
        "#!/usr/bin/python3\nimport json, os, sys\n"
        "assert os.environ['CONTROL_PLANE_API_KEY'] == 'synthetic' and 'synthetic' not in sys.argv\n"
        "assert sys.argv[sys.argv.index('--mcp-command')+1].endswith('/run-mcp')\n"
        "print(json.dumps({'ready':True}))\n"
    )
    fake.chmod(0o700)
    (repo / "data" / "tunnel.json").write_text(json.dumps(
        {"client": str(fake), "runtime_key": "synthetic", "tunnel_id": "tunnel_sample"}
    ))
    assert json.loads(run(sys.executable, "connect-tunnel.py").stdout)["ready"]

print("PASS: fresh and repeated setup, private permissions, portable agents, MCP startup, tunnel arguments")
