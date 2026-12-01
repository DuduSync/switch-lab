#!/usr/bin/env python3
"""Ajusta o ini do Eden por seção (0.5 Safe). Uso: eden-config.py <ini> <backend> <res> [log_filter]."""
import configparser
import os
import sys

path, backend, resolution = sys.argv[1], sys.argv[2], sys.argv[3]
log_filter = sys.argv[4] if len(sys.argv) > 4 else ""

cfg = configparser.RawConfigParser(strict=False, delimiters=("=",), interpolation=None)
cfg.optionxform = str
os.makedirs(os.path.dirname(path), exist_ok=True)
if os.path.exists(path):
    cfg.read(path, encoding="utf-8")

section_of = {
    "backend": "Renderer",
    "resolution_setup": "Renderer",
    "use_vsync": "Renderer",
    "scaling_filter": "Renderer",
    "gpu_accuracy": "Renderer",
    "vulkan_device": "Renderer",
    "output_engine": "Audio",
    "audio_muted": "Audio",
    "use_docked_mode": "System",
    "fast_gpu_time": "System",
    "memory_layout_mode": "Core",
    "cpu_backend": "Core",
    "use_multi_core": "Core",
    "use_disk_shader_cache": "Core",
    "keyboard_enabled": "Controls",
    "enable_joycon_driver": "Controls",
    "enable_procon_driver": "Controls",
    "enable_udp_controller": "Controls",
    "log_filter": "Miscellaneous",
    "gpu_log_level": "Debugging",
    "gpu_log_vulkan_calls": "Debugging",
    "gpu_log_memory_tracking": "Debugging",
    "gpu_log_driver_debug": "Debugging",
}
values = {
    "use_docked_mode": os.environ.get("SWITCH_LAB_DOCKED", "1"),
    "use_disk_shader_cache": os.environ.get("SWITCH_LAB_SHADER_CACHE", "true"),
    "backend": backend,
    "resolution_setup": resolution,
    "use_vsync": "0",
    "scaling_filter": "0",
    "gpu_accuracy": "0",
    "output_engine": os.environ.get("SWITCH_LAB_AUDIO", "3"),
    "audio_muted": "true",
    "fast_gpu_time": "1",
    "memory_layout_mode": "0",     # 4 GiB
    "cpu_backend": "1",            # NCE
    "use_multi_core": "true",
    "keyboard_enabled": "true",
    "enable_joycon_driver": "false",
    "enable_procon_driver": "false",
    "enable_udp_controller": "false",
    "gpu_log_level": "0",
    "gpu_log_vulkan_calls": "false",
    "gpu_log_memory_tracking": "false",
    "gpu_log_driver_debug": "false",
}
if log_filter:
    values["log_filter"] = f'"{log_filter}"'

for key, value in values.items():
    sec = section_of[key]
    if not cfg.has_section(sec):
        cfg.add_section(sec)
    cfg.set(sec, key + "\\default", "false")
    cfg.set(sec, key, value)

with open(path, "w", encoding="utf-8") as fh:
    cfg.write(fh, space_around_delimiters=False)
print(f"config ok: {path}")
