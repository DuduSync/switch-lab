#!/usr/bin/env python3
"""switch-lab MCP 0.6.0 — Eden nativo bionic + Turnip headless.

Melhorias sobre a 0.5:
- leitura atômica do PPM (nunca entrega frame truncado);
- screenshot "fresh" espera o próximo frame do Eden;
- memória real do processo (RSS/PSS/threads/CPU instantâneo);
- health check com detecção de assert/FORTIFY no log;
- benchmark com amostras únicas e média ponderada pelo intervalo;
- lab_record em timelapse honesto (não é 60 FPS; vídeo real exige Vulkan).

Sem X11, sem APK, sem rede.
"""
from __future__ import annotations

import base64
import glob
import io
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

HOME = Path(os.environ.get("HOME", "/data/data/com.termux/files/home"))
LAB = Path(os.environ.get("SWITCH_LAB_ROOT", str(HOME / "switch-lab-0.6")))
SHOTS = LAB / "shots"
LOGS = LAB / "logs"
RECORDINGS = LAB / "recordings"
STATE = LAB / "state" / "mcp-state.json"
PPM = SHOTS / "headless.ppm"
FIFO = STATE.parent / "control.fifo"
RUN = LAB / "scripts" / "run-headless.sh"
for d in (SHOTS, LOGS, STATE.parent, RECORDINGS):
    d.mkdir(parents=True, exist_ok=True)

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
PERF = re.compile(r"(?:\[\s*([0-9.]+)\]\s*)?.*?HeadlessPerf fps=([0-9.]+) speed=([0-9.]+)")
FRAME = re.compile(
    r"HeadlessFrame fps=([0-9.]+) avg_ms=([0-9.]+) p50_ms=([0-9.]+) "
    r"p95_ms=([0-9.]+) p99_ms=([0-9.]+) max_ms=([0-9.]+) frames=(\d+)")

_rec_lock = threading.Lock()
_rec: dict = {"thread": None, "stop": None, "dir": None, "interval": 0.0, "frames": 0}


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


def _proc_state(pid) -> str | None:
    try:
        data = Path(f"/proc/{int(pid)}/stat").read_text()
        return data[data.rfind(")") + 2]
    except Exception:
        return None


def alive(pid) -> bool:
    try:
        p = int(pid)
    except Exception:
        return False
    # Zumbi não está vivo: o processo terminou, só falta o waitpid.
    if _proc_state(p) == "Z":
        try:
            os.waitpid(p, os.WNOHANG)
        except Exception:
            pass
        return False
    try:
        os.kill(p, 0)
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


def clean(s: str) -> str:
    return ANSI.sub("", s)


# ---------------------------------------------------------------- PPM / frame

def _parse_ppm(data: bytes):
    if not data.startswith(b"P6"):
        return None
    idx = 2
    tokens = []
    while len(tokens) < 3:
        while idx < len(data) and data[idx] in b" \t\r\n":
            idx += 1
        if idx < len(data) and data[idx:idx + 1] == b"#":
            while idx < len(data) and data[idx] not in b"\r\n":
                idx += 1
            continue
        start = idx
        while idx < len(data) and data[idx] not in b" \t\r\n":
            idx += 1
        if start == idx:
            return None
        tokens.append(int(data[start:idx]))
    idx += 1
    w, h, maxv = tokens
    if maxv != 255 or w <= 0 or h <= 0:
        return None
    need = w * h * 3
    if len(data) - idx < need:
        return None
    return w, h, data[idx:idx + need]


def read_ppm(path: Path = PPM, timeout: float = 5.0):
    """Lê o PPM só quando ele está completo e estável (sem frame rasgado)."""
    deadline = time.monotonic() + timeout
    prev = None
    last = None
    while time.monotonic() < deadline:
        try:
            st1 = path.stat()
            data = path.read_bytes()
            st2 = path.stat()
        except FileNotFoundError:
            time.sleep(0.05)
            continue
        sig = (st1.st_mtime_ns, st1.st_size)
        parsed = _parse_ppm(data)
        if parsed and sig == (st2.st_mtime_ns, st2.st_size):
            last = parsed
            if prev == sig:
                return last
            prev = sig
        else:
            prev = None
        time.sleep(0.05)
    return last


def ppm_to_png(data, out: Path) -> None:
    w, h, rgb = data
    try:
        from PIL import Image
        Image.frombytes("RGB", (w, h), rgb).save(out)
        return
    except Exception:
        pass
    tmp_ppm = out.with_suffix(".tmp.ppm")
    tmp_ppm.write_bytes(b"P6\n%d %d\n255\n" % (w, h) + rgb)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(tmp_ppm),
                    "-frames:v", "1", "-y", str(out)], capture_output=True)
    tmp_ppm.unlink(missing_ok=True)


# ---------------------------------------------------------------- processo

def tool_start(game: str = "", backend: str = "vulkan", args: str = "",
               capture_interval: int = 5, profile: str = "safe") -> dict:
    st = load_state()
    if alive(st.get("pid")):
        return err(f"emulador já rodando (pid {st['pid']}); use lab_stop")
    if not RUN.exists():
        return err(f"launcher ausente: {RUN}")
    if game:
        g = Path(game).expanduser()
        if not g.exists():
            return err(f"jogo não existe: {g}")
        game = str(g.resolve())
    log = LOGS / f"emu-{now()}.log"
    env = os.environ.copy()
    env["SWITCH_LAB_ROOT"] = str(LAB)
    env["SWITCH_LAB_GAME"] = game
    env["SWITCH_LAB_BACKEND"] = backend
    env["SWITCH_LAB_ARGS"] = args
    env["SWITCH_LAB_PROFILE"] = profile
    env["SWITCH_LAB_CAPTURE_INTERVAL"] = str(max(1, int(capture_interval)))
    fh = log.open("ab")
    p = subprocess.Popen(["bash", str(RUN)], stdout=fh, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, env=env, start_new_session=True)
    st = {"pid": p.pid, "game": game or None, "log": str(log),
          "started_at": datetime.now().isoformat(timespec="seconds"),
          "last_screenshot": None, "crashes": st.get("crashes", 0),
          "profile": profile, "capture_interval": capture_interval}
    save_state(st)
    time.sleep(1.5)
    if not alive(p.pid):
        return err(f"processo morreu no start; veja {log}")
    return text(f"headless iniciado pid={p.pid} jogo={game or '(nenhum)'} log={log}")


def tool_stop() -> dict:
    st = load_state()
    pid = st.get("pid")
    if not alive(pid):
        try:
            os.waitpid(int(pid), os.WNOHANG)
        except Exception:
            pass
        st["pid"] = None
        save_state(st)
        return text("emulador já encerrado")
    forced = False
    try:
        os.killpg(os.getpgid(int(pid)), signal.SIGTERM)
    except Exception:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except Exception:
            pass
    for _ in range(80):
        if not alive(pid):
            break
        time.sleep(0.1)
    if alive(pid):
        forced = True
        try:
            os.killpg(os.getpgid(int(pid)), signal.SIGKILL)
        except Exception:
            try:
                os.kill(int(pid), signal.SIGKILL)
            except Exception:
                pass
        for _ in range(20):
            if not alive(pid):
                break
            time.sleep(0.05)
    st["pid"] = None
    save_state(st)
    try:
        os.waitpid(int(pid), os.WNOHANG)
    except Exception:
        pass
    return text(f"processo {pid} encerrado" + (" (SIGKILL após timeout)" if forced else " (SIGTERM limpo)"))


def tool_restart() -> dict:
    old = load_state()
    game = old.get("game") or ""
    stop = tool_stop()
    st = load_state()
    st["crashes"] = st.get("crashes", 0) + 1
    save_state(st)
    start = tool_start(game, profile=old.get("profile", "safe"),
                       capture_interval=old.get("capture_interval", 5))
    return text(f"recovery: {stop['content'][0]['text']} | {start['content'][0]['text']}")


def tool_screenshot(full: bool = True, fresh: bool = True, max_wait_ms: int = 7000,
                    path_override: str = "") -> dict:
    if not PPM.exists():
        return err("capture PPM ainda não existe; o jogo está rodando?")
    target = Path(path_override).expanduser() if path_override else SHOTS / f"shot-{now()}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    waited = 0
    if fresh:
        t0 = time.time()
        base = PPM.stat().st_mtime_ns
        deadline = t0 + max(0, max_wait_ms) / 1000.0
        while time.time() < deadline:
            try:
                if PPM.stat().st_mtime_ns != base:
                    break
            except FileNotFoundError:
                pass
            time.sleep(0.05)
        waited = int((time.time() - t0) * 1000)
    parsed = read_ppm(PPM, timeout=5.0)
    if not parsed:
        return err("PPM incompleto/inválido após espera; captura pode estar falhando")
    ppm_to_png(parsed, target)
    st = load_state()
    st["last_screenshot"] = str(target)
    save_state(st)
    extra = None
    if full:
        try:
            extra = [{"type": "image", "data": base64.b64encode(target.read_bytes()).decode(),
                      "mimeType": "image/png"}]
        except Exception:
            extra = None
    w, h, _ = parsed
    note = f"screenshot: {target} ({w}x{h}, espera {waited} ms)"
    if fresh and waited >= max_wait_ms:
        note += " [aviso: frame não atualizou; pode estar congelado]"
    return text(note, extra)


# ---------------------------------------------------------------- input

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


def tool_input_seq(keys: str = "a", count: int = 10, interval_ms: int = 100) -> dict:
    """Envia N taps em sequência; útil para teste de perda de eventos."""
    count = max(1, min(int(count), 500))
    interval = max(10, min(int(interval_ms), 5000)) / 1000.0
    sent = 0
    for _ in range(count):
        ok, msg = send_lines([f"key {keys} tap"])
        if not ok:
            return err(f"falhou no evento {sent + 1}: {msg}")
        sent += 1
        time.sleep(interval)
    return text(f"input_seq: {sent} taps de '{keys}' a cada {int(interval * 1000)} ms")


def tool_pad_button(button: str = "", action: str = "tap") -> dict:
    if not button:
        return err("botão vazio (a, b, x, y, l, r, zl, zr, plus, minus, left, up, right, down, home, capture)")
    action = action if action in ("down", "up", "tap") else "tap"
    ok, msg = send_lines([f"pad button {button} {action}"])
    return text(f"pad {button} {action}") if ok else err(msg)


def tool_pad_axis(axis: str = "", value: float = 0.0) -> dict:
    axis = (axis or "").lower()
    if axis not in ("lx", "ly", "rx", "ry"):
        return err("axis: lx|ly|rx|ry")
    v = max(-1.0, min(1.0, float(value)))
    ok, msg = send_lines([f"pad axis {axis} {v:.4f}"])
    return text(f"pad axis {axis}={v:.3f}") if ok else err(msg)


def tool_pad_reset() -> dict:
    ok, msg = send_lines(["pad reset"])
    return text("pad reset") if ok else err(msg)


# ---------------------------------------------------------------- log / telemetria

def strip_log_lines(path: Path) -> list[str]:
    try:
        return [clean(x) for x in path.read_text(errors="replace").splitlines()]
    except Exception:
        return []


def tool_log(lines: int = 80, grep: str = "") -> dict:
    st = load_state()
    path = Path(st.get("log") or "")
    if not path.exists():
        return err("sem log; lab_start primeiro")
    data = strip_log_lines(path)
    if grep:
        data = [x for x in data if re.search(grep, x, re.I)]
    return text("\n".join(data[-max(1, min(lines, 500)):]) or "(vazio)")


def parse_perf(path: Path) -> list[dict]:
    out = []
    for line in strip_log_lines(path):
        m = PERF.search(line)
        if m:
            out.append({"t": float(m.group(1)) if m.group(1) else None,
                        "fps": float(m.group(2)), "speed": float(m.group(3))})
    return out


def parse_frame_stats(path: Path) -> list[dict]:
    out = []
    for line in strip_log_lines(path):
        m = FRAME.search(line)
        if m:
            out.append({"fps": float(m.group(1)), "avg_ms": float(m.group(2)),
                        "p50_ms": float(m.group(3)), "p95_ms": float(m.group(4)),
                        "p99_ms": float(m.group(5)), "max_ms": float(m.group(6)),
                        "frames": int(m.group(7))})
    return out


def tool_fps() -> dict:
    st = load_state()
    path = Path(st.get("log") or "")
    rows = parse_perf(path) if path.exists() else []
    frames = parse_frame_stats(path) if path.exists() else []
    last = rows[-1] if rows else {"fps": None, "speed": None}
    last["age_s"] = round(time.time() - path.stat().st_mtime, 1) if path.exists() else None
    last["samples"] = len(rows)
    last["frame"] = frames[-1] if frames else None
    return text(json.dumps(last))


def tool_benchmark(seconds: int = 10) -> dict:
    seconds = max(3, min(int(seconds), 120))
    st = load_state()
    path = Path(st.get("log") or "")
    seen = 0
    frame_seen = 0
    collected: list[dict] = []
    frame_rows: list[dict] = []
    t0 = time.time()
    while time.time() - t0 < seconds:
        rows = parse_perf(path) if path.exists() else []
        if len(rows) > seen:
            collected.extend(rows[seen:])
            seen = len(rows)
        frames = parse_frame_stats(path) if path.exists() else []
        if len(frames) > frame_seen:
            frame_rows.extend(frames[frame_seen:])
            frame_seen = len(frames)
        time.sleep(0.25)
    window = [r for r in collected if r["fps"] > 0]
    fps = [r["fps"] for r in window]
    # peso = intervalo entre amostras do Eden (ou capture_interval)
    weights = []
    for i, r in enumerate(window):
        if r["t"] is not None and i > 0 and window[i - 1]["t"] is not None:
            weights.append(max(0.1, r["t"] - window[i - 1]["t"]))
        else:
            weights.append(float(st.get("capture_interval", 5)))
    wavg = sum(f * w for f, w in zip(fps, weights)) / sum(weights) if fps else None
    temps = read_temps()
    return text(json.dumps({
        "seconds": seconds,
        "samples": len(fps),
        "fps_avg": round(sum(fps) / len(fps), 1) if fps else None,
        "fps_weighted": round(wavg, 1) if wavg else None,
        "fps_min": min(fps) if fps else None,
        "fps_max": max(fps) if fps else None,
        "speed_avg": round(sum(r["speed"] for r in window) / len(window), 1) if window else None,
        "frame_last": frame_rows[-1] if frame_rows else None,
        "frame_p99_worst_ms": max((r["p99_ms"] for r in frame_rows), default=None),
        "frame_max_worst_ms": max((r["max_ms"] for r in frame_rows), default=None),
        "temp_c": temps,
        "game": st.get("game"),
        "note": "p99 vem do Present path (HeadlessFrame); médias de 5 s não mostram stutter",
    }, ensure_ascii=False))


def read_temps() -> dict:
    zones = {}
    for z in glob.glob("/sys/class/thermal/thermal_zone*/temp"):
        try:
            name = Path(z).parent.joinpath("type").read_text().strip()
            if re.search(r"gpu|cpu|battery|ddr", name, re.I):
                zones[name] = round(int(Path(z).read_text().strip()) / 1000, 1)
        except Exception:
            pass
    return zones


def tool_temp() -> dict:
    return text(json.dumps({"celsius": read_temps()}, ensure_ascii=False))


def _read_status(pid: int) -> dict:
    out = {}
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                out[k.strip()] = v.strip()
    except Exception:
        pass
    return out


def _read_rollup(pid: int) -> dict:
    out = {}
    try:
        for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                out[k.strip()] = v.strip()
    except Exception:
        pass
    return out


def _cpu_pct(pid: int, sample_s: float = 0.4) -> float | None:
    try:
        clk = os.sysconf("SC_CLK_TCK")
        a = Path(f"/proc/{pid}/stat").read_text().split()
        ta = int(a[13]) + int(a[14])
        time.sleep(sample_s)
        b = Path(f"/proc/{pid}/stat").read_text().split()
        tb = int(b[13]) + int(b[14])
        return round((tb - ta) / clk / sample_s * 100.0, 1)
    except Exception:
        return None


def tool_mem() -> dict:
    st = load_state()
    pid = st.get("pid")
    if not alive(pid):
        return err("emulador não está rodando")
    pid = int(pid)
    status = _read_status(pid)
    rollup = _read_rollup(pid)

    def kb(d, k):
        try:
            return round(int(d[k].split()[0]) / 1024, 1)
        except Exception:
            return None

    return text(json.dumps({
        "pid": pid,
        "rss_mb": kb(status, "VmRSS"),
        "rss_peak_mb": kb(status, "VmHWM"),
        "pss_mb": kb(rollup, "Pss"),
        "private_dirty_mb": kb(rollup, "Private_Dirty"),
        "swap_mb": kb(rollup, "Swap"),
        "threads": int(status.get("Threads", 0) or 0),
        "cpu_pct": _cpu_pct(pid),
        "game": st.get("game"),
    }, ensure_ascii=False))


def tool_health() -> dict:
    st = load_state()
    pid = st.get("pid")
    running = alive(pid)
    path = Path(st.get("log") or "")
    tail = strip_log_lines(path)[-400:] if path.exists() else []
    fatal = [x for x in tail if re.search(
        r"FORTIFY|Aborted|Segmentation|assert|host_memory\.cpp:\d+", x, re.I)
        and "Out-of-range unmap" not in x]
    warnings = [x for x in tail if re.search(r"Critical|Error", x, re.I) and x not in fatal]
    ppm_age = round(time.time() - PPM.stat().st_mtime, 1) if PPM.exists() else None
    fifo = FIFO.exists()
    verdict = "dead" if not running else ("running_with_errors" if fatal else "running")
    return text(json.dumps({
        "verdict": verdict,
        "running": running,
        "pid": pid if running else None,
        "game": st.get("game"),
        "crashes": st.get("crashes", 0),
        "ppm_age_s": ppm_age,
        "fifo": fifo,
        "log": str(path) if path.exists() else None,
        "fatal": fatal[-5:],
        "warnings": warnings[-5:],
        "out_of_range_unmap": [x for x in tail if "Out-of-range unmap" in x][-2:],
    }, ensure_ascii=False, indent=2))


def tool_status() -> dict:
    st = load_state()
    path = Path(st.get("log") or "")
    rows = parse_perf(path) if path.exists() else []
    frames = parse_frame_stats(path) if path.exists() else []
    running = alive(st.get("pid"))
    info = {"mode": "headless-turnip", "version": "0.6.0",
            "running": running, "pid": st.get("pid") if running else None,
            "game": st.get("game"), "log": st.get("log"),
            "fps_last": rows[-1] if rows else None,
            "frame_last": frames[-1] if frames else None,
            "last_screenshot": st.get("last_screenshot"),
            "ppm": str(PPM) if PPM.exists() else None,
            "fifo": str(FIFO) if FIFO.exists() else None,
            "recording": _rec["dir"] is not None}
    if running:
        status = _read_status(int(st["pid"]))
        rollup = _read_rollup(int(st["pid"]))
        try:
            info["rss_mb"] = round(int(status.get("VmRSS", "0 kB").split()[0]) / 1024, 1)
        except Exception:
            pass
        try:
            info["pss_mb"] = round(int(rollup.get("Pss", "0 kB").split()[0]) / 1024, 1)
        except Exception:
            pass
        info["threads"] = int(status.get("Threads", 0) or 0)
    return text(json.dumps(info, ensure_ascii=False, indent=2))


# ---------------------------------------------------------------- timelapse

def _record_loop(stop: threading.Event, outdir: Path, interval: float) -> None:
    idx = 0
    while not stop.is_set():
        parsed = read_ppm(PPM, timeout=5.0)
        if parsed:
            idx += 1
            ppm_to_png(parsed, outdir / f"frame-{idx:06d}.png")
            with _rec_lock:
                _rec["frames"] = idx
        stop.wait(interval)


def tool_record(action: str = "start", interval_s: float = 1.0) -> dict:
    global _rec
    action = (action or "start").lower()
    if action == "start":
        if _rec["dir"] is not None:
            return err(f"já gravando em {_rec['dir']}")
        if not PPM.exists():
            return err("sem frame PPM; inicie o jogo primeiro")
        interval = max(0.2, min(float(interval_s), 10.0))
        outdir = RECORDINGS / f"rec-{now()}"
        outdir.mkdir(parents=True, exist_ok=True)
        stop = threading.Event()
        _rec = {"thread": None, "stop": stop, "dir": outdir,
                "interval": interval, "frames": 0}
        t = threading.Thread(target=_record_loop, args=(stop, outdir, interval), daemon=True)
        _rec["thread"] = t
        t.start()
        return text(f"gravando timelapse em {outdir} (1 frame a cada {interval:.1f}s; "
                    f"não é vídeo 60 FPS)")
    if action == "stop":
        with _rec_lock:
            if _rec["dir"] is None:
                return text("nada gravando")
            stop = _rec["stop"]
            outdir = _rec["dir"]
            t = _rec["thread"]
            interval = _rec["interval"]
            frames = _rec["frames"]
        if stop:
            stop.set()
        if t:
            t.join(timeout=8)
        video = outdir / "timelapse.mp4"
        rc = None
        if frames >= 2:
            rc = subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-framerate",
                 f"{1.0 / interval:.4f}", "-i", str(outdir / "frame-%06d.png"),
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-y", str(video)],
                capture_output=True).returncode
        _rec = {"thread": None, "stop": None, "dir": None, "interval": 0.0, "frames": 0}
        return text(f"timelapse parado: {frames} frames em {outdir}"
                    + (f"; vídeo={video}" if video.exists() else
                       f"; ffmpeg_rc={rc}"))
    if action == "status":
        return text(json.dumps({"dir": str(_rec["dir"]) if _rec["dir"] else None,
                                "frames": _rec["frames"],
                                "interval": _rec["interval"]}, ensure_ascii=False))
    return err("action: start|stop|status")


# ---------------------------------------------------------------- diversos

def tool_display(action: str = "start") -> dict:
    return text("modo headless: sem X11/Xvfb; capture vem do Eden")


def tool_probe() -> dict:
    return text(json.dumps({"ppm": PPM.exists(), "fifo": FIFO.exists(),
                            "running": alive(load_state().get("pid")),
                            "root": str(LAB)}))


TOOLS = [
    {"name": "lab_status", "description": "Estado do lab headless Turnip (inclui RSS/PSS/threads).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_start", "description": "Inicia Eden nativo headless com Turnip. game é caminho local.",
     "inputSchema": {"type": "object", "properties": {
         "game": {"type": "string"}, "backend": {"type": "string", "default": "vulkan"},
         "args": {"type": "string", "default": ""},
         "capture_interval": {"type": "integer", "default": 5},
         "profile": {"type": "string", "enum": ["safe", "performance", "quality"], "default": "safe"}}}},
    {"name": "lab_stop", "description": "Encerra o emulador headless (SIGTERM, SIGKILL após 8s).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_restart", "description": "Recupera o último jogo.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_screenshot", "description": "Frame PPM atômico -> PNG. fresh espera o próximo capture.",
     "inputSchema": {"type": "object", "properties": {
         "full": {"type": "boolean", "default": True},
         "fresh": {"type": "boolean", "default": True},
         "max_wait_ms": {"type": "integer", "default": 7000},
         "path": {"type": "string", "default": ""}}}},
    {"name": "lab_mem", "description": "RSS/PSS/threads/CPU instantâneo do processo Eden.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_health", "description": "Checa processo, PPM e erros (assert/FORTIFY) no log.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_input_key", "description": "Tecla via FIFO SDL; combos com +; hold_ms opcional.",
     "inputSchema": {"type": "object", "properties": {
         "combo": {"type": "string"}, "hold_ms": {"type": "integer", "default": 0}},
       "required": ["combo"]}},
    {"name": "lab_input_seq", "description": "N taps em sequência para teste de perda de eventos.",
     "inputSchema": {"type": "object", "properties": {
         "keys": {"type": "string", "default": "a"},
         "count": {"type": "integer", "default": 10},
         "interval_ms": {"type": "integer", "default": 100}}}},
    {"name": "lab_pad_button", "description": "Botão do gamepad virtual nativo do Eden (a/b/x/y/l/r/zl/zr/dpad/etc).",
     "inputSchema": {"type": "object", "properties": {
         "button": {"type": "string"},
         "action": {"type": "string", "enum": ["down", "up", "tap"], "default": "tap"}},
       "required": ["button"]}},
    {"name": "lab_pad_axis", "description": "Analógico real do gamepad virtual: lx/ly/rx/ry em -1..1.",
     "inputSchema": {"type": "object", "properties": {
         "axis": {"type": "string", "enum": ["lx", "ly", "rx", "ry"]},
         "value": {"type": "number"}}, "required": ["axis", "value"]}},
    {"name": "lab_pad_reset", "description": "Neutraliza botões e analógicos do gamepad virtual.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_input_analog", "description": "Analógico por teclado: left=setas, right=IJKL (default Eden).",
     "inputSchema": {"type": "object", "properties": {
         "stick": {"type": "string", "enum": ["left", "right"]},
         "x": {"type": "number"}, "y": {"type": "number"},
         "hold_ms": {"type": "integer", "default": 250}}, "required": ["stick", "x", "y"]}},
    {"name": "lab_input_click", "description": "Headless não tem mouse; use lab_input_key.",
     "inputSchema": {"type": "object", "properties": {
         "x": {"type": "integer"}, "y": {"type": "integer"},
         "button": {"type": "integer", "default": 1}}, "required": ["x", "y"]}},
    {"name": "lab_log", "description": "Log do emulador headless (sem códigos ANSI).",
     "inputSchema": {"type": "object", "properties": {
         "lines": {"type": "integer", "default": 80}, "grep": {"type": "string", "default": ""}}}},
    {"name": "lab_fps", "description": "Último HeadlessPerf fps/speed do log.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_benchmark", "description": "FPS min/max/média ponderada por N segundos.",
     "inputSchema": {"type": "object", "properties": {
         "seconds": {"type": "integer", "default": 10}}}},
    {"name": "lab_temperature", "description": "Temperaturas CPU/GPU/DDR/bateria.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "lab_record", "description": "Timelapse de frames (não é vídeo 60 FPS).",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "enum": ["start", "stop", "status"], "default": "start"},
         "interval_s": {"type": "number", "default": 1.0}}}},
    {"name": "lab_display", "description": "No-op no modo headless.",
     "inputSchema": {"type": "object", "properties": {
         "action": {"type": "string", "default": "start"}}}},
    {"name": "lab_probe", "description": "Checa PPM/FIFO/processo/root.",
     "inputSchema": {"type": "object", "properties": {}}},
]

DISPATCH = {
    "lab_status": lambda a: tool_status(),
    "lab_start": lambda a: tool_start(a.get("game", ""), a.get("backend", "vulkan"),
                                      a.get("args", ""), int(a.get("capture_interval", 5)),
                                      a.get("profile", "safe")),
    "lab_stop": lambda a: tool_stop(),
    "lab_restart": lambda a: tool_restart(),
    "lab_screenshot": lambda a: tool_screenshot(bool(a.get("full", True)),
                                                bool(a.get("fresh", True)),
                                                int(a.get("max_wait_ms", 7000)),
                                                str(a.get("path", ""))),
    "lab_mem": lambda a: tool_mem(),
    "lab_health": lambda a: tool_health(),
    "lab_input_key": lambda a: tool_key(a.get("combo", ""), int(a.get("hold_ms", 0))),
    "lab_input_seq": lambda a: tool_input_seq(str(a.get("keys", "a")),
                                              int(a.get("count", 10)),
                                              int(a.get("interval_ms", 100))),
    "lab_pad_button": lambda a: tool_pad_button(str(a.get("button", "")),
                                                str(a.get("action", "tap"))),
    "lab_pad_axis": lambda a: tool_pad_axis(str(a.get("axis", "")),
                                            float(a.get("value", 0.0))),
    "lab_pad_reset": lambda a: tool_pad_reset(),
    "lab_input_analog": lambda a: tool_analog(a.get("stick", "left"), float(a.get("x", 0)),
                                               float(a.get("y", 0)), int(a.get("hold_ms", 250))),
    "lab_input_click": lambda a: err("headless sem mouse; use lab_input_key"),
    "lab_log": lambda a: tool_log(int(a.get("lines", 80)), str(a.get("grep", ""))),
    "lab_fps": lambda a: tool_fps(),
    "lab_benchmark": lambda a: tool_benchmark(int(a.get("seconds", 10))),
    "lab_temperature": lambda a: tool_temp(),
    "lab_display": lambda a: tool_display(a.get("action", "start")),
    "lab_record": lambda a: tool_record(str(a.get("action", "start")),
                                        float(a.get("interval_s", 1.0))),
    "lab_probe": lambda a: tool_probe(),
}


def handle(msg: dict):
    method = msg.get("method", "")
    mid = msg.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": mid, "result": {
            "protocolVersion": msg.get("params", {}).get("protocolVersion") or "2025-11-25",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "switch-lab-0.6", "version": "0.6.0"},
            "instructions": "Eden nativo headless com Turnip. lab_start/lab_screenshot/lab_mem/"
                            "lab_benchmark/lab_health/lab_input_key. Sem X11, sem APK, sem rede."}}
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
