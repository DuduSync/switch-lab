#!/usr/bin/env python3
"""Ajusta o ini do Eden de forma idempotente. Uso: eden-config.py <ini> <backend>."""
import os
import re
import sys

path = sys.argv[1]
backend = sys.argv[2]
os.makedirs(os.path.dirname(path), exist_ok=True)
s = open(path).read() if os.path.exists(path) else "[Renderer]\n[Controls]\n[Core]\n"


def setkv(text: str, key: str, value: str) -> str:
    text = re.sub(r"(?m)^" + re.escape(key) + r"\\default=.*$",
                  key + "\\default=false", text)
    if re.search(r"(?m)^" + re.escape(key) + r"=", text):
        text = re.sub(r"(?m)^" + re.escape(key) + r"=.*$", key + "=" + value, text)
    else:
        text += f"\n{key}={value}\n"
    return text


for k, v in [
    ("backend", backend),
    ("keyboard_enabled", "true"),
    ("resolution_setup", "1"),
    ("use_vsync", "0"),
    ("gpu_accuracy", "0"),
    ("cpu_backend", "1"),
    ("audio_engine", "3"),
]:
    s = setkv(s, k, v)

open(path, "w").write(s)
print(f"config ok: {path} backend={backend}")
