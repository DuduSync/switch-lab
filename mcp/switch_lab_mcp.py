#!/usr/bin/env python3
"""switch-lab-mcp: controle headless do laboratório Switch no Termux.

Protocolo MCP stdio (JSON-RPC 2.0, newline-delimited). Sem dependências externas.
Ferramentas: display, start/stop, screenshot, input, log, fps, temperatura,
status, gravação e recuperação de crash.

Nunca lê arquivos de jogo fora do caminho explicitamente pedido e nunca
envia nada para a rede.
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
LAB = Path(os.environ.get("SWITCH_LAB_ROOT", str(HOME / "switch-lab")))
SHOTS = LAB / "shots"
LOGS = LAB / "logs"
STATE_DIR = LAB / "state"
STATE_FILE = STATE_DIR / "mcp-state.json"
DISPLAY_NUM = os.environ.get("SWITCH_LAB_DISPLAY", ":99")
RUN_SCRIPT = LAB / "scripts" / "run-emu.sh"

for d in (SHOTS, LOGS, STATE_DIR):
    d.mkdir(parents=True, exist_ok=True)


def now() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {"pid": None, "game": None, "backend": "vulkan", "display": DISPLAY_NUM,
                "last_screenshot": None, "recording": None, "started_at": None,
                "crashes": 0, "profile": None}


def save_state(s: dict) -> None:
    STATE_FILE.write_text(json.dumps(s, indent=2, ensure_ascii=False))


def run(cmd: list[str], timeout: int = 20, env_extra: dict | None = None) -> tuple[int, str]:
    env = os.environ.copy()
    env["DISPLAY"] = DISPLAY_NUM
    if env_extra:
        env.update(env_extra)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timeout"
    except Exception as e:
        return 1, str(e)


def text_result(msg: str, extra: list | None = None) -> dict:
    content = [{"type": "text", "text": msg}]
    if extra:
        content.extend(extra)
    return {"content": content}


def error_result(msg: str) -> dict:
    return {"content": [{"type": "text", "text": f"ERRO: {msg}"}], "isError": True}


def alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def ensure_display(action: str = "start") -> str:
    """Sobe Xvfb + openbox se necessário. TCP ligado; unix socket em $PREFIX/tmp."""
    rc, out = run(["pgrep", "-f", f"^Xvfb {re.escape(DISPLAY_NUM)} "])
    running = rc == 0 and out.strip() != ""
    if action == "stop":
        if running:
            run(["pkill", "-f", f"^Xvfb {re.escape(DISPLAY_NUM)} "])
            return f"Xvfb {DISPLAY_NUM} encerrado"
        return f"Xvfb {DISPLAY_NUM} já estava encerrado"
    if not running:
        log = LOGS / "xvfb.log"
        with log.open("ab") as fh:
            subprocess.Popen(
                ["Xvfb", DISPLAY_NUM, "-screen", "0", "1280x720x24", "-ac",
                 "-listen", "tcp", "-nolisten", "unix"],
                stdout=fh, stderr=subprocess.STDOUT, start_new_session=True,
            )
        time.sleep(1.5)
    rc, out = run(["xdpyinfo"])
    if rc != 0:
        return f"Xvfb não responde em {DISPLAY_NUM}: {out[:200]}"
    run(["pgrep", "-f", "^openbox"])  # apenas cheque
    rc2, _ = run(["pgrep", "-f", "openbox --sm-disable"])
    if rc2 != 0:
        with (LOGS / "openbox.log").open("ab") as fh:
            subprocess.Popen(["openbox", "--sm-disable"], stdout=fh,
                             stderr=subprocess.STDOUT, start_new_session=True)
        time.sleep(0.7)
    return f"display {DISPLAY_NUM} pronto (1280x720)"


def tool_start(game: str = "", backend: str = "vulkan", args: str = "") -> dict:
    st = load_state()
    if alive(st.get("pid")):
        return error_result(f"emulador já rodando (pid {st['pid']}); use lab_stop primeiro")
    ensure_display("start")
    if not RUN_SCRIPT.exists():
        return error_result(f"script não encontrado: {RUN_SCRIPT}")
    log_path = LOGS / f"emu-{now()}.log"
    env = os.environ.copy()
    env.update({
        "DISPLAY": DISPLAY_NUM,
        "SWITCH_LAB_GAME": str(Path(game).resolve()) if game else "",
        "SWITCH_LAB_BACKEND": str(backend),
        "SWITCH_LAB_ARGS": str(args),
        "VK_ICD_FILENAMES": str(HOME / ".config" / "switch-lab" / "freedreno_icd.json"),
    })
    fh = log_path.open("ab")
    p = subprocess.Popen(["bash", str(RUN_SCRIPT)], stdout=fh, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, env=env, start_new_session=True,
                         cwd=str(LAB))
    st.update({"pid": p.pid, "game": game or None, "backend": backend,
               "display": DISPLAY_NUM, "log": str(log_path),
               "started_at": datetime.now().isoformat(timespec="seconds")})
    save_state(st)
    time.sleep(1.0)
    if not alive(p.pid):
        return error_result(f"processo morreu no start; veja {log_path}")
    return text_result(f"iniciado pid={p.pid} backend={backend} jogo={game or '(nenhum)'} log={log_path}")


def tool_stop() -> dict:
    st = load_state()
    pid = st.get("pid")
    if not alive(pid):
        st["pid"] = None
        save_state(st)
        return text_result("emulador já encerrado")
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except Exception:
        try:
            os.kill(pid, signal.SIGTERM)
        except Exception:
            pass
    for _ in range(30):
        if not alive(pid):
            break
        time.sleep(0.1)
    if alive(pid):
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except Exception:
            pass
    st["pid"] = None
    save_state(st)
    return text_result(f"processo {pid} encerrado")


def tool_screenshot(full: bool = True) -> dict:
    st = load_state()
    out = SHOTS / f"shot-{now()}.png"
    rc, msg = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "x11grab",
                   "-video_size", "1280x720", "-framerate", "5",
                   "-i", f"{DISPLAY_NUM}.0", "-frames:v", "1", "-y", str(out)], timeout=30)
    if rc != 0 or not out.exists():
        return error_result(f"ffmpeg x11grab falhou: {msg[:200]}")
    st["last_screenshot"] = str(out)
    save_state(st)
    try:
        b64 = base64.b64encode(out.read_bytes()).decode("ascii")
        image = {"type": "image", "data": b64, "mimeType": "image/png"}
    except Exception:
        image = None
    extra = [image] if (full and image) else None
    return text_result(f"screenshot: {out}", extra)


def tool_input_key(combo: str, hold_ms: int = 0) -> dict:
    if not combo:
        return error_result("comando de tecla vazio")
    if hold_ms > 0:
        seq = ["xdotool", "keydown", "--clearmodifiers", combo]
        rc, msg = run(seq)
        time.sleep(min(hold_ms, 5000) / 1000.0)
        run(["xdotool", "keyup", "--clearmodifiers", combo])
    else:
        rc, msg = run(["xdotool", "key", "--clearmodifiers", combo])
    return text_result(f"key {combo} enviado") if rc == 0 else error_result(msg[:200])


def tool_input_type(value: str) -> dict:
    rc, msg = run(["xdotool", "type", "--clearmodifiers", "--delay", "12", value])
    return text_result("texto enviado") if rc == 0 else error_result(msg[:200])


def tool_input_click(x: int, y: int, button: int = 1) -> dict:
    rc, msg = run(["xdotool", "mousemove", str(x), str(y), "click", str(button)])
    return text_result(f"click {x},{y} botão {button}") if rc == 0 else error_result(msg[:200])


# Mapeamento analógico: Eden usa setas para stick esquerdo e IJKL para direito.
ANALOG_MAP = {
    "left": {"up": "Up", "down": "Down", "left": "Left", "right": "Right"},
    "right": {"up": "i", "down": "k", "left": "j", "right": "l"},
}


def tool_input_analog(stick: str, x: float, y: float, hold_ms: int = 250) -> dict:
    """Analógico emulado por teclado (Eden Default: setas / IJKL)."""
    mapping = ANALOG_MAP.get(stick)
    if not mapping:
        return error_result("stick deve ser 'left' ou 'right'")
    x = max(-1.0, min(1.0, float(x)))
    y = max(-1.0, min(1.0, float(y)))
    if abs(x) < 0.15 and abs(y) < 0.15:
        return text_result("analógico neutro (nenhuma tecla)")
    keys = []
    if x > 0.15:
        keys.append(mapping["right"])
    elif x < -0.15:
        keys.append(mapping["left"])
    if y > 0.15:
        keys.append(mapping["up"])
    elif y < -0.15:
        keys.append(mapping["down"])
    for k in keys:
        run(["xdotool", "keydown", "--clearmodifiers", k])
    time.sleep(min(max(hold_ms, 50), 5000) / 1000.0)
    for k in keys:
        run(["xdotool", "keyup", "--clearmodifiers", k])
    return text_result(f"analógico {stick} ({x:.2f},{y:.2f}) -> {', '.join(keys)}")


def tool_log(lines: int = 80, grep: str = "") -> dict:
    st = load_state()
    path = Path(st.get("log") or "")
    if not path.exists():
        return error_result("sem log de emulator; use lab_start primeiro")
    try:
        data = path.read_text(errors="replace").splitlines()
    except Exception as e:
        return error_result(str(e))
    if grep:
        data = [ln for ln in data if re.search(grep, ln, re.I)]
    return text_result("\n".join(data[-max(1, min(lines, 500)):]) or "(vazio)")


def tool_fps() -> dict:
    """Lê FPS do título da janela do Eden (atualizado a cada 2 s) e do log."""
    rc, out = run(["xdotool", "search", "--name", "Eden"])
    fps = None
    windows = []
    if rc == 0:
        for wid in out.split():
            _, name = run(["xdotool", "getwindowname", wid])
            if name:
                windows.append(name)
                m = re.search(r"FPS:\s*([0-9]+(?:\.[0-9]+)?)", name)
                if m:
                    fps = float(m.group(1))
    if fps is None:
        st = load_state()
        path = Path(st.get("log") or "")
        if path.exists():
            tail = path.read_text(errors="replace")[-20000:]
            ms = re.findall(r"FPS:\s*([0-9]+(?:\.[0-9]+)?)", tail)
            if ms:
                fps = float(ms[-1])
    return text_result(json.dumps({"fps": fps, "windows": windows}, ensure_ascii=False))


def tool_benchmark(seconds: int = 10) -> dict:
    """Amostra FPS do título da janela por N segundos e devolve estatísticas."""
    seconds = max(3, min(int(seconds), 30))
    st = load_state()
    samples = []
    for _ in range(seconds):
        rc, out = run(["xdotool", "search", "--name", "Eden"])
        if rc == 0 and out.split():
            _, name = run(["xdotool", "getwindowname", out.split()[0]])
            m = re.search(r"FPS:\s*([0-9]+(?:\.[0-9]+)?)", name or "")
            if m:
                samples.append(float(m.group(1)))
        time.sleep(1)
    zones = {}
    for path in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            n = Path(path).parent.joinpath("type").read_text().strip()
            if re.search(r"gpu|cpu", n, re.I):
                zones[n] = round(int(Path(path).read_text().strip()) / 1000.0, 1)
        except Exception:
            pass
    result = {
        "seconds": seconds,
        "samples": len(samples),
        "fps_avg": round(sum(samples) / len(samples), 1) if samples else None,
        "fps_min": min(samples) if samples else None,
        "fps_max": max(samples) if samples else None,
        "temp_c": zones,
        "game": st.get("game"),
        "backend": st.get("backend"),
    }
    return text_result(json.dumps(result, ensure_ascii=False))


def tool_temperature() -> dict:
    zones = {}
    for path in sorted(glob.glob("/sys/class/thermal/thermal_zone*/temp")):
        try:
            name = Path(path).parent.joinpath("type").read_text().strip()
            value = int(Path(path).read_text().strip()) / 1000.0
            zones[name] = round(value, 1)
        except Exception:
            continue
    interesting = {k: v for k, v in zones.items()
                   if re.search(r"gpu|cpu|ddr|battery", k, re.I)}
    return text_result(json.dumps({"celsius": interesting or zones,
                                   "all_zones": len(zones)}, ensure_ascii=False))


def tool_status() -> dict:
    st = load_state()
    pid = st.get("pid")
    rc, wins = run(["xdotool", "search", "--onlyvisible", "--name", "."])
    st2 = {
        "emulator_running": alive(pid),
        "pid": pid if alive(pid) else None,
        "game": st.get("game"),
        "backend": st.get("backend"),
        "display": st.get("display"),
        "log": st.get("log"),
        "last_screenshot": st.get("last_screenshot"),
        "uptime_s": (int(time.time() - datetime.fromisoformat(st["started_at"]).timestamp())
                     if st.get("started_at") else None),
        "crashes": st.get("crashes", 0),
        "x11_windows": len(wins.split()) if rc == 0 else 0,
        "recording": st.get("recording"),
    }
    return text_result(json.dumps(st2, ensure_ascii=False, indent=2))


def tool_restart() -> dict:
    old = load_state()
    game, backend, args = old.get("game") or "", old.get("backend") or "vulkan", ""
    stop = tool_stop()
    # tool_stop já gravou pid=None; recarregar evita ressurreição do PID antigo.
    st = load_state()
    st["crashes"] = st.get("crashes", 0) + 1
    save_state(st)
    start = tool_start(game, backend, args)
    return text_result(f"recuperação: {stop['content'][0]['text']} | {start['content'][0]['text']}")


def tool_display(action: str = "start") -> dict:
    return text_result(ensure_display(action))


def tool_record(action: str = "start") -> dict:
    st = load_state()
    if action == "stop":
        proc = st.get("recording")
        if not proc:
            return error_result("nenhuma gravação ativa")
        try:
            os.kill(int(proc["pid"]), signal.SIGINT)
        except Exception:
            pass
        time.sleep(1)
        st["recording"] = None
        save_state(st)
        return text_result(f"gravação salva: {proc['path']}")
    out = SHOTS / f"record-{now()}.mp4"
    with (LOGS / "ffmpeg-record.log").open("ab") as fh:
        p = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "x11grab",
             "-video_size", "1280x720", "-framerate", "30", "-i", f"{DISPLAY_NUM}.0",
             "-c:v", "libx264", "-preset", "ultrafast", "-y", str(out)],
            stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            start_new_session=True)
    st["recording"] = {"pid": p.pid, "path": str(out)}
    save_state(st)
    return text_result(f"gravando {out} (pid {p.pid}); use lab_record stop")


TOOLS = [
    {"name": "lab_status", "description": "Estado do laboratório: processo, PID, display, janela, log, último print, gravação.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_display", "description": "Inicia/para Xvfb :99 + openbox headless.",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["start", "stop"], "default": "start"}}}},
    {"name": "lab_start", "description": "Inicia o emulador Eden via run-emu.sh. game é um caminho local; nada é enviado para fora.",
     "inputSchema": {"type": "object", "properties": {
         "game": {"type": "string", "description": "path local de .nro/.nsp/.xci"},
         "backend": {"type": "string", "enum": ["vulkan", "null", "opengl"], "default": "vulkan"},
         "args": {"type": "string", "description": "argumentos de programa passados ao convidado", "default": ""}},
       "required": []}},
    {"name": "lab_stop", "description": "Encerra o emulador e seus filhos.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_restart", "description": "Recuperação de crash: para e reinicia com o último jogo/backend.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_screenshot", "description": "Captura PNG do Xvfb e devolve o arquivo e a imagem para o agente ver.",
     "inputSchema": {"type": "object", "properties": {
         "full": {"type": "boolean", "description": "incluir imagem em base64 na resposta", "default": True}}}},
    {"name": "lab_input_key", "description": "Tecla/combo X11 (xdotool), com hold opcional em ms.",
     "inputSchema": {"type": "object", "properties": {
         "combo": {"type": "string", "description": "ex.: a, Return, ctrl+c, space"},
         "hold_ms": {"type": "integer", "default": 0}}, "required": ["combo"]}},
    {"name": "lab_input_type", "description": "Digita texto no display headless.",
     "inputSchema": {"type": "object", "properties": {"value": {"type": "string"}}, "required": ["value"]}},
    {"name": "lab_input_click", "description": "Move o mouse e clica em (x,y).",
     "inputSchema": {"type": "object", "properties": {
         "x": {"type": "integer"}, "y": {"type": "integer"}, "button": {"type": "integer", "default": 1}},
       "required": ["x", "y"]}},
    {"name": "lab_input_analog", "description": "Analógico emulado por teclado: stick left=setas, right=IJKL (mapeamento padrão Eden). x,y em [-1,1].",
     "inputSchema": {"type": "object", "properties": {
         "stick": {"type": "string", "enum": ["left", "right"]},
         "x": {"type": "number"}, "y": {"type": "number"},
         "hold_ms": {"type": "integer", "default": 250}}, "required": ["stick", "x", "y"]}},
    {"name": "lab_log", "description": "Últimas N linhas do log do emulador, com filtro regex opcional.",
     "inputSchema": {"type": "object", "properties": {
         "lines": {"type": "integer", "default": 80}, "grep": {"type": "string", "default": ""}}}},
    {"name": "lab_fps", "description": "FPS lido do título da janela (Eden atualiza a cada 2 s) ou do log.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_temperature", "description": "Temperaturas de CPU/GPU/DDR/bateria via sysfs, em °C.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_benchmark", "description": "Amostra FPS do título do Eden por N segundos; retorna média/min/máx, temperaturas e jogo.",
     "inputSchema": {"type": "object", "properties": {
         "seconds": {"type": "integer", "default": 10}}}},
    {"name": "lab_record", "description": "Grava o Xvfb em MP4 (x11grab + libx264).",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["start", "stop"], "default": "start"}}}},
    {"name": "lab_probe", "description": "Auto-teste: sobe display, desenha janela X, envia teclas e compara pixels.",
     "inputSchema": {"type": "object", "properties": {}}},
]


def tool_probe() -> dict:
    ensure_display("start")
    rc, out = run(["pgrep", "-f", "switch-lab/tools/xprobe"])
    if rc != 0:
        penv = os.environ.copy()
        penv["DISPLAY"] = DISPLAY_NUM
        subprocess.Popen([str(LAB / "tools" / "xprobe")],
                         stdin=subprocess.DEVNULL,
                         stdout=(LOGS / "xprobe.log").open("ab"),
                         stderr=subprocess.STDOUT, env=penv, start_new_session=True)
        time.sleep(1.5)
    before = SHOTS / f"probe-before-{now()}.png"
    after = SHOTS / f"probe-after-{now()}.png"
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "x11grab",
         "-video_size", "1280x720", "-framerate", "5", "-i", f"{DISPLAY_NUM}.0",
         "-frames:v", "1", "-y", str(before)], timeout=30)
    rc2, wid = run(["xdotool", "search", "--name", "switch-lab xprobe"])
    if rc2 == 0 and wid.split():
        w = wid.split()[0]
        run(["xdotool", "windowfocus", "--sync", w])
        run(["xdotool", "key", "--clearmodifiers", "a"])
    time.sleep(0.6)
    run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "x11grab",
         "-video_size", "1280x720", "-framerate", "5", "-i", f"{DISPLAY_NUM}.0",
         "-frames:v", "1", "-y", str(after)], timeout=30)
    same = before.exists() and after.exists() and before.read_bytes() == after.read_bytes()
    return text_result(json.dumps({"before": str(before), "after": str(after),
                                   "pixels_changed": not same}))


DISPATCH = {
    "lab_status": lambda a: tool_status(),
    "lab_display": lambda a: tool_display(a.get("action", "start")),
    "lab_start": lambda a: tool_start(a.get("game", ""), a.get("backend", "vulkan"), a.get("args", "")),
    "lab_stop": lambda a: tool_stop(),
    "lab_restart": lambda a: tool_restart(),
    "lab_screenshot": lambda a: tool_screenshot(bool(a.get("full", True))),
    "lab_input_key": lambda a: tool_input_key(a.get("combo", ""), int(a.get("hold_ms", 0))),
    "lab_input_type": lambda a: tool_input_type(a.get("value", "")),
    "lab_input_click": lambda a: tool_input_click(int(a.get("x", 0)), int(a.get("y", 0)), int(a.get("button", 1))),
    "lab_input_analog": lambda a: tool_input_analog(a.get("stick", "left"), float(a.get("x", 0)), float(a.get("y", 0)), int(a.get("hold_ms", 250))),
    "lab_log": lambda a: tool_log(int(a.get("lines", 80)), str(a.get("grep", ""))),
    "lab_fps": lambda a: tool_fps(),
    "lab_temperature": lambda a: tool_temperature(),
    "lab_benchmark": lambda a: tool_benchmark(int(a.get("seconds", 10))),
    "lab_record": lambda a: tool_record(a.get("action", "start")),
    "lab_probe": lambda a: tool_probe(),
}


def handle(msg: dict) -> dict | None:
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        params = msg.get("params", {})
        version = params.get("protocolVersion") or "2025-11-25"
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "switch-lab-mcp", "version": "0.2.0"},
            "instructions": "Laboratório Switch headless no Termux. Use lab_status, lab_start, lab_screenshot, lab_input_*, lab_log, lab_fps, lab_temperature e lab_restart. Nada é enviado à rede.",
        }}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": mid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name", "")
        args = params.get("arguments") or {}
        fn = DISPATCH.get(name)
        if not fn:
            return {"jsonrpc": "2.0", "id": mid,
                    "error": {"code": -32602, "message": f"tool desconhecida: {name}"}}
        try:
            result = fn(args)
        except Exception as e:
            result = error_result(f"{type(e).__name__}: {e}")
        return {"jsonrpc": "2.0", "id": mid, "result": result}
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": -32601, "message": f"method not found: {method}"}}


def main() -> None:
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
