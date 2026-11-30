#!/usr/bin/env python3
"""Ajusta o ini do Eden de forma idempotente. Uso: eden-config.py <ini> <backend>."""
import os
import re
import sys

path = sys.argv[1]
backend = sys.argv[2]
resolution = sys.argv[3] if len(sys.argv) > 3 else "1"
log_filter = sys.argv[4] if len(sys.argv) > 4 else ""
os.makedirs(os.path.dirname(path), exist_ok=True)
s = open(path).read() if os.path.exists(path) else "[Renderer]\n[Controls]\n[Core]\n"


def setkv(text: str, key: str, value: str) -> str:
    text = re.sub(r"(?m)^" + re.escape(key) + r"\\default=.*$",
                  lambda m: key + "\\default=false", text)
    if re.search(r"(?m)^" + re.escape(key) + r"=", text):
        text = re.sub(r"(?m)^" + re.escape(key) + r"=.*$", lambda m: key + "=" + value, text)
    else:
        text += f"\n{key}={value}\n"
    return text


for k, v in [
    ("backend", backend),
    ("keyboard_enabled", "true"),
    ("resolution_setup", resolution),
    ("use_vsync", "0"),
    ("gpu_accuracy", "0"),
    ("cpu_backend", "1"),
    ("audio_engine", "3"),
]:
    s = setkv(s, k, v)

if not log_filter:
    log_filter = "*:Warning"
s = setkv(s, "log_filter", f'"{log_filter}"')
for k, v in [("gpu_log_level", "0"), ("gpu_log_vulkan_calls", "false"),
             ("gpu_log_memory_tracking", "false"), ("gpu_log_driver_debug", "false")]:
    s = setkv(s, k, v)

open(path, "w").write(s)
print(f"config ok: {path} backend={backend}")
