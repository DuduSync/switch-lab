#!/usr/bin/env python3
"""Testa o protocolo pad via FIFO sem emulador."""
import importlib.util
import os
import tempfile
import threading
import time
from pathlib import Path

root = Path(tempfile.mkdtemp(prefix="switchlab-pad-"))
os.environ["SWITCH_LAB_ROOT"] = str(root)
p = Path(__file__).resolve().parent.parent / "mcp" / "switch_lab_mcp.py"
spec = importlib.util.spec_from_file_location("m", p)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
m.STATE.parent.mkdir(parents=True, exist_ok=True)
os.mkfifo(m.FIFO)

lines = []
stop = threading.Event()


def reader():
    with open(m.FIFO, "r") as fh:
        while not stop.is_set():
            line = fh.readline()
            if not line:
                break
            lines.append(line.strip())
            if len(lines) >= 3:
                break


t = threading.Thread(target=reader, daemon=True)
t.start()
time.sleep(0.2)
print(m.tool_pad_button("a", "tap")["content"][0]["text"])
print(m.tool_pad_axis("lx", 0.5)["content"][0]["text"])
print(m.tool_pad_reset()["content"][0]["text"])
for _ in range(30):
    if len(lines) >= 3:
        break
    time.sleep(0.1)
stop.set()
print("lines:", lines)
assert "pad button a tap" in lines, lines
assert "pad axis lx 0.5000" in lines, lines
assert "pad reset" in lines, lines
print("PAD_OK")
