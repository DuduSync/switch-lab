#!/usr/bin/env python3
"""E2E do MCP 0.6: sobe Celeste, mede, captura, checa saúde e encerra."""
import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

LAB = Path(os.environ.get("SWITCH_LAB_ROOT", str(Path.home() / "switch-lab-0.6")))
MCP = LAB / "mcp" / "switch_lab_mcp.py"
GAME = os.environ.get(
    "GAME",
    str(Path.home() / "switch-lab/games/Celeste/nsp/Celeste [01002B30028F6000][v0] (1.10 GB).nsp"),
)
OUT = LAB / "logs" / f"e2e-{time.strftime('%Y%m%d-%H%M%S')}.json"

env = os.environ.copy()
env["SWITCH_LAB_ROOT"] = str(LAB)
p = subprocess.Popen([sys.executable, str(MCP)], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
next_id = 0


def rpc(method, params=None):
    global next_id
    next_id += 1
    msg = {"jsonrpc": "2.0", "id": next_id, "method": method, "params": params or {}}
    p.stdin.write(json.dumps(msg) + "\n")
    p.stdin.flush()
    line = p.stdout.readline()
    if not line:
        raise RuntimeError(f"MCP morreu; stderr={p.stderr.read()[:1000]}")
    return json.loads(line)


def call(name, args=None):
    r = rpc("tools/call", {"name": name, "arguments": args or {}})
    return r.get("result", r)


def txt(result):
    try:
        return result["content"][0]["text"]
    except Exception:
        return json.dumps(result)


report = {}
try:
    rpc("initialize")
    report["tools"] = len(rpc("tools/list")["result"]["tools"])
    report["start"] = txt(call("lab_start", {"game": GAME, "capture_interval": 5}))
    time.sleep(18)
    report["status_1"] = txt(call("lab_status"))
    report["benchmark"] = txt(call("lab_benchmark", {"seconds": 12}))
    shot = call("lab_screenshot", {"fresh": True, "max_wait_ms": 7000})
    report["screenshot"] = txt(shot)
    for item in shot.get("content", []):
        if item.get("type") == "image":
            img = LAB / "shots" / "e2e.png"
            img.write_bytes(base64.b64decode(item["data"]))
            report["image"] = str(img)
    report["mem"] = txt(call("lab_mem"))
    report["health"] = txt(call("lab_health"))
    report["pad_a"] = txt(call("lab_pad_button", {"button": "a", "action": "tap"}))
    report["pad_axis"] = txt(call("lab_pad_axis", {"axis": "lx", "value": 1.0}))
    time.sleep(1)
    report["pad_reset"] = txt(call("lab_pad_reset"))
    report["stop"] = txt(call("lab_stop"))
finally:
    try:
        p.stdin.close()
    except Exception:
        pass
    try:
        p.wait(timeout=5)
    except Exception:
        p.kill()

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps(report, ensure_ascii=False, indent=2))
print(f"\nrelatorio: {OUT}")
