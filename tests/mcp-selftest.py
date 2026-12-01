#!/usr/bin/env python3
"""Self-test do MCP 0.6 sem emulador: PPM atômico, PNG, JSON-RPC e tools."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(tempfile.mkdtemp(prefix="switchlab-selftest-"))
os.environ["SWITCH_LAB_ROOT"] = str(root)
mod_path = Path(__file__).resolve().parent.parent / "mcp" / "switch_lab_mcp.py"
spec = importlib.util.spec_from_file_location("switch_lab_mcp", mod_path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

# PPM 64x32 com gradiente RGB
w, h = 64, 32
rgb = bytes([(x * 4) % 256 for x in range(w) for _ in range(h) for _ in range(3)])
m.SHOTS.mkdir(parents=True, exist_ok=True)
m.PPM.write_bytes(b"P6\n%d %d\n255\n" % (w, h) + rgb)

parsed = m.read_ppm(m.PPM, timeout=2.0)
assert parsed and parsed[0] == w and parsed[1] == h and len(parsed[2]) == w * h * 3, "PPM parse"
print("ppm_ok", parsed[0], parsed[1])

shot = m.tool_screenshot(full=True, fresh=False)
assert not shot.get("isError"), shot
png = Path(json.loads("{}") if False else root / "shots").glob("shot-*.png")
png = sorted((root / "shots").glob("shot-*.png"))[-1]
assert png.exists() and png.stat().st_size > 100, "PNG"
print("png_ok", png.name, png.stat().st_size)

# JSON-RPC via stdio
env = os.environ.copy()
env["SWITCH_LAB_ROOT"] = str(root)
p = subprocess.Popen([sys.executable, str(mod_path)], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, text=True, env=env)
msgs = [
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
     "params": {"name": "lab_probe", "arguments": {}}},
    {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
     "params": {"name": "lab_health", "arguments": {}}},
]
out, _ = p.communicate("\n".join(json.dumps(x) for x in msgs) + "\n", timeout=20)
lines = [json.loads(x) for x in out.splitlines() if x.strip()]
assert len(lines) == 4, f"respostas={len(lines)}"
assert lines[0]["result"]["serverInfo"]["name"].startswith("switch-lab"), lines[0]
assert len(lines[1]["result"]["tools"]) >= 15, len(lines[1]["result"]["tools"])
print("rpc_ok tools=", len(lines[1]["result"]["tools"]))
print("probe=", lines[2]["result"]["content"][0]["text"])
print("health_verdict=", json.loads(lines[3]["result"]["content"][0]["text"])["verdict"])
print("ALL_OK")
