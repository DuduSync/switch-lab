#!/usr/bin/env python3
"""switch-lab 0.4 MCP — Eden nativo bionic + Turnip headless.

Frames vêm do capture PPM interno do Eden; input vai por FIFO SDL.
Sem X11, sem APK, sem rede.
"""
from __future__ import annotations

import base64
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HOME = Path(os.environ.get("HOME", "/data/data/com.termux/files/home"))
LAB = Path(os.environ.get("SWITCH_LAB_ROOT", str(HOME / "switch-lab-0.5")))
SHOTS = LAB / "shots"
LOGS = LAB / "logs"
STATE = LAB / "state" / "mcp-state.json"
PPM = SHOTS / "headless.ppm"
FIFO = STATE.parent / "control.fifo"
RUN = LAB / "scripts" / "run-headless.sh"
for d in (SHOTS, LOGS, STATE.parent):
    d.mkdir(parents=True, exist_ok=True)


def now() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {"pid": None, "game": None, "log": None, "started_at": None,
                "last_screenshot": None, "crashes": 0}


def save_state(s: dict) -> None:
    STATE.write_text(json.dumps(s, indent=2, ensure_ascii=False))


def alive(pid) -> bool:
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        return False


def text(msg: str, extra=None) -> dict:
    content = [{"type": "text", "text": msg}]
    if extra:
        content.extend(extra)
    return {"content": content}


def err(msg: str) -> dict:
    return {"content": [{"type": "text", "text": f"ERRO: {msg}"}], "isError": True}


def tool_start(game: str = "", backend: str = "vulkan", args: str = "") -> dict:
    st = load_state()
    if alive(st.get("pid")):
        return err(f"emulador já rodando (pid {st['pid']}); use lab_stop")
    if not RUN.exists():
        return err(f"launcher ausente: {RUN}")
    log = LOGS / f"emu-{now()}.log"
    env = os.environ.copy()
    env["SWITCH_LAB_GAME"] = str(Path(game).resolve()) if game else ""
    env["SWITCH_LAB_BACKEND"] = backend
    env["SWITCH_LAB_ARGS"] = args
    fh = log.open("ab")
    p = subprocess.Popen(["bash", str(RUN)], stdout=fh, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    st = {"pid": p.pid, "game": game or None, "log": str(log),
          "started_at": datetime.now().isoformat(timespec="seconds"),
          "last_screenshot": None, "crashes": st.get("crashes", 0)}
    save_state(st)
    time.sleep(1.5)
    if not alive(p.pid):
        return err(f"processo morreu no start; veja {log}")
    return text(f"headless iniciado pid={p.pid} jogo={game or '(nenhum)'} log={log}")


def tool_stop() -> dict:
    st = load_state()
    pid = st.get("pid")
    if not alive(pid):
        st["pid"] = None
        save_state(st)
        return text("emulador já encerrado")
    try:
        os.killpg(os.getpgid(int(pid)), signal.SIGTERM)
    except Exception:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except Exception:
            pass
    for _ in range(40):
        if not alive(pid):
            break
        time.sleep(0.1)
    if alive(pid):
        try:
            os.killpg(os.getpgid(int(pid)), signal.SIGKILL)
        except Exception:
            pass
    st["pid"] = None
    save_state(st)
    return text(f"processo {pid} encerrado")


def tool_restart() -> dict:
    old = load_state()
    game, backend = old.get("game") or "", "vulkan"
    stop = tool_stop()
    st = load_state()
    st["crashes"] = st.get("crashes", 0) + 1
    save_state(st)
    start = tool_start(game, backend)
    return text(f"recovery: {stop['content'][0]['text']} | {start['content'][0]['text']}")


def tool_screenshot(full: bool = True) -> dict:
    if not PPM.exists():
        return err("capture PPM ainda não existe; o jogo está rodando?")
    out = SHOTS / f"shot-{now()}.png"
    try:
        from PIL import Image
        Image.open(PPM).save(out)
    except Exception:
        rc = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(PPM),
                             "-frames:v", "1", "-y", str(out)], capture_output=True)
        if rc.returncode != 0 or not out.exists():
            return err("falha ao converter PPM em PNG")
    st = load_state()
    st["last_screenshot"] = str(out)
    save_state(st)
    extra = None
    if full:
        try:
            extra = [{"type": "image", "data": base64.b64encode(out.read_bytes()).decode(),
                      "mimeType": "image/png"}]
        except Exception:
            extra = None
    return text(f"screenshot: {out}", extra)


def send_lines(lines: list[str]) -> tuple[bool, str]:
    if not FIFO.exists():
        return False, "FIFO de controle não existe; emulador headless não iniciou"
    try:
        fd = os.open(FIFO, os.O_WRONLY | os.O_NONBLOCK)
        try:
            os.write(fd, ("".join(line + "\n" for line in lines)).encode())
        finally:
            os.close(fd)
        return True, "ok"
    except OSError as e:
        return False, str(e)


def tool_key(combo: str, hold_ms: int = 0) -> dict:
    if not combo:
        return err("tecla vazia")
    parts = [p for p in combo.split("+") if p]
    if len(parts) == 1 and hold_ms <= 0:
        ok, msg = send_lines([f"key {parts[0]} tap"])
        return text(f"key {combo} tap") if ok else err(msg)
    lines = [f"key {p} down" for p in parts]
    ok, msg = send_lines(lines)
    if not ok:
        return err(msg)
    time.sleep(min(max(hold_ms, 40), 5000) / 1000.0)
    send_lines([f"key {p} up" for p in reversed(parts)])
    return text(f"key {combo} enviado")


ANALOG = {
    "left": {"up": "Up", "down": "Down", "left": "Left", "right": "Right"},
    "right": {"up": "i", "down": "k", "left": "j", "right": "l"},
}


def tool_analog(stick: str, x: float, y: float, hold_ms: int = 250) -> dict:
    m = ANALOG.get(stick)
    if not m:
        return err("stick: left|right")
    keys = []
    if x > 0.15:
        keys.append(m["right"])
    elif x < -0.15:
        keys.append(m["left"])
    if y > 0.15:
        keys.append(m["up"])
    elif y < -0.15:
        keys.append(m["down"])
    if not keys:
        return text("analógico neutro")
    ok, msg = send_lines([f"key {k} down" for k in keys])
    if not ok:
        return err(msg)
    time.sleep(min(max(hold_ms, 50), 5000) / 1000.0)
    send_lines([f"key {k} up" for k in reversed(keys)])
    return text(f"analógico {stick} -> {', '.join(keys)}")


def tool_log(lines: int = 80, grep: str = "") -> dict:
    st = load_state()
    path = Path(st.get("log") or "")
    if not path.exists():
        return err("sem log; lab_start primeiro")
    data = path.read_text(errors="replace").splitlines()
    if grep:
        data = [x for x in data if re.search(grep, x, re.I)]
    return text("\n".join(data[-max(1, min(lines, 500)):]) or "(vazio)")


def parse_perf(log: Path) -> list[dict]:
    try:
        text = log.read_text(errors="replace")
    except Exception:
        return []
    out = []
    for m in re.finditer(r"HeadlessPerf fps=([0-9.]+) speed=([0-9.]+)", text):
        out.append({"fps": float(m.group(1)), "speed": float(m.group(2))})
    return out


def tool_fps() -> dict:
    st = load_state()
    path = Path(st.get("log") or "")
    rows = parse_perf(path) if path.exists() else []
    last = rows[-1] if rows else {"fps": None, "speed": None}
    return text(json.dumps(last))


def tool_benchmark(seconds: int = 10) -> dict:
    seconds = max(3, min(int(seconds), 60))
    st = load_state()
    path = Path(st.get("log") or "")
    samples = []
    for _ in range(seconds):
        rows = parse_perf(path) if path.exists() else []
        if rows:
            samples.append(rows[-1]["fps"])
        time.sleep(1)
    zones = {}
    for z in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            name = Path(z).parent.joinpath("type").read_text().strip()
            if re.search(r"gpu|cpu", name, re.I):
                zones[name] = round(int(Path(z).read_text().strip()) / 1000, 1)
        except Exception:
            pass
    return text(json.dumps({
        "seconds": seconds,
        "samples": len(samples),
        "fps_avg": round(sum(samples) / len(samples), 1) if samples else None,
        "fps_min": min(samples) if samples else None,
        "fps_max": max(samples) if samples else None,
        "temp_c": zones,
        "game": st.get("game"),
    }, ensure_ascii=False))


def tool_temp() -> dict:
    zones = {}
    for z in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            name = Path(z).parent.joinpath("type").read_text().strip()
            if re.search(r"gpu|cpu|battery|ddr", name, re.I):
                zones[name] = round(int(Path(z).read_text().strip()) / 1000, 1)
        except Exception:
            pass
    return text(json.dumps({"celsius": zones}, ensure_ascii=False))


def tool_status() -> dict:
    st = load_state()
    path = Path(st.get("log") or "")
    rows = parse_perf(path) if path.exists() else []
    return text(json.dumps({
        "mode": "headless-turnip",
        "running": alive(st.get("pid")),
        "pid": st.get("pid") if alive(st.get("pid")) else None,
        "game": st.get("game"),
        "log": st.get("log"),
        "fps_last": rows[-1] if rows else None,
        "last_screenshot": st.get("last_screenshot"),
        "ppm": str(PPM) if PPM.exists() else None,
        "fifo": str(FIFO) if FIFO.exists() else None,
    }, ensure_ascii=False, indent=2))


def tool_display(action: str = "start") -> dict:
    return text("modo headless: sem X11/Xvfb; capture vem do Eden")


def tool_record(action: str = "start") -> dict:
    return err("gravação de vídeo no 0.4 ainda não; use lab_screenshot em sequência")


def tool_probe() -> dict:
    return text(json.dumps({"ppm": PPM.exists(), "fifo": FIFO.exists(),
                            "running": alive(load_state().get("pid"))}))


TOOLS = [
    {"name": "lab_status", "description": "Estado do lab headless Turnip.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_start", "description": "Inicia Eden nativo headless com Turnip. game é caminho local.",
     "inputSchema": {"type": "object", "properties": {
         "game": {"type": "string"}, "backend": {"type": "string", "default": "vulkan"},
         "args": {"type": "string", "default": ""}}}},
    {"name": "lab_stop", "description": "Encerra o emulador headless.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_restart", "description": "Recupera o último jogo.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_screenshot", "description": "Converte o último frame PPM em PNG e devolve imagem.",
     "inputSchema": {"type": "object", "properties": {
         "full": {"type": "boolean", "default": True}}}},
    {"name": "lab_input_key", "description": "Tecla via FIFO SDL; combos com +; hold_ms opcional.",
     "inputSchema": {"type": "object", "properties": {
         "combo": {"type": "string"}, "hold_ms": {"type": "integer", "default": 0}},
       "required": ["combo"]}},
    {"name": "lab_input_analog", "description": "Analógico por teclado: left=setas, right=IJKL (default Eden).",
     "inputSchema": {"type": "object", "properties": {
         "stick": {"type": "string", "enum": ["left", "right"]},
         "x": {"type": "number"}, "y": {"type": "number"},
         "hold_ms": {"type": "integer", "default": 250}}, "required": ["stick", "x", "y"]}},
    {"name": "lab_input_click", "description": "Headless não tem mouse; use lab_input_key.",
     "inputSchema": {"type": "object", "properties": {
         "x": {"type": "integer"}, "y": {"type": "integer"},
         "button": {"type": "integer", "default": 1}}, "required": ["x", "y"]}},
    {"name": "lab_log", "description": "Log do emulador headless.",
     "inputSchema": {"type": "object", "properties": {
         "lines": {"type": "integer", "default": 80}, "grep": {"type": "string", "default": ""}}}},
    {"name": "lab_fps", "description": "Último HeadlessPerf fps/speed do log.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_benchmark", "description": "Média/min/máx de FPS headless por N segundos.",
     "inputSchema": {"type": "object", "properties": {
         "seconds": {"type": "integer", "default": 10}}}},
    {"name": "lab_temperature", "description": "Temperaturas CPU/GPU/DDR/bateria.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_display", "description": "No-op no modo headless.",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "default": "start"}}}},
    {"name": "lab_record", "description": "Não implementado no 0.5.",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "default": "start"}}}},
    {"name": "lab_probe", "description": "Checa PPM/FIFO/processo.",
     "inputSchema": {"type": "object", "properties": {}}},
]

DISPATCH = {
    "lab_status": lambda a: tool_status(),
    "lab_start": lambda a: tool_start(a.get("game", ""), a.get("backend", "vulkan"), a.get("args", "")),
    "lab_stop": lambda a: tool_stop(),
    "lab_restart": lambda a: tool_restart(),
    "lab_screenshot": lambda a: tool_screenshot(bool(a.get("full", True))),
    "lab_input_key": lambda a: tool_key(a.get("combo", ""), int(a.get("hold_ms", 0))),
    "lab_input_analog": lambda a: tool_analog(a.get("stick", "left"), float(a.get("x", 0)), float(a.get("y", 0)), int(a.get("hold_ms", 250))),
    "lab_input_click": lambda a: err("headless sem mouse; use lab_input_key"),
    "lab_log": lambda a: tool_log(int(a.get("lines", 80)), str(a.get("grep", ""))),
    "lab_fps": lambda a: tool_fps(),
    "lab_benchmark": lambda a: tool_benchmark(int(a.get("seconds", 10))),
    "lab_temperature": lambda a: tool_temp(),
    "lab_display": lambda a: tool_display(a.get("action", "start")),
    "lab_record": lambda a: tool_record(a.get("action", "start")),
    "lab_probe": lambda a: tool_probe(),
}


def handle(msg: dict):
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": msg.get("params", {}).get("protocolVersion") or "2025-11-25",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "switch-lab-0.5", "version": "0.5.0"},
            "instructions": "Eden nativo headless com Turnip. lab_start/lab_screenshot/lab_benchmark/lab_input_key. Sem X11, sem APK, sem rede."}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = msg.get("params", {}).get("name", "")
        args = msg.get("params", {}).get("arguments") or {}
        fn = DISPATCH.get(name)
        if not fn:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": name}}
        try:
            return {"jsonrpc": "2.0", "id": mid, "result": fn(args)}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": mid, "result": err(f"{type(e).__name__}: {e}")}
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": method}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
