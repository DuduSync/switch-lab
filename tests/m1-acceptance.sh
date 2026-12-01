#!/usr/bin/env bash
# Teste de aceitação do M1: roda Celeste, espera telemetria real, mede memória,
# encerra com SIGTERM e verifica se o teardown foi limpo.
# Uso: GAME=/caminho/jogo.nsp OUT=~/m1-report.txt bash m1-acceptance.sh [segundos]
set -u

LAB="${SWITCH_LAB_ROOT:-$HOME/switch-lab-0.6}"
GAME="${GAME:-$HOME/switch-lab/games/Celeste/nsp/Celeste [01002B30028F6000][v0] (1.10 GB).nsp}"
OUT="${OUT:-$LAB/logs/m1-report-$(date +%Y%m%d-%H%M%S).txt}"
RUN_SECONDS="${1:-40}"

mkdir -p "$LAB/logs" "$LAB/shots" "$LAB/state"
rm -f "$LAB/shots/headless.ppm" "$LAB/shots/headless.ppm.tmp" "$LAB/state/control.fifo"

export SWITCH_LAB_GAME="$GAME"
export SWITCH_LAB_CAPTURE_INTERVAL="${SWITCH_LAB_CAPTURE_INTERVAL:-5}"
export SWITCH_LAB_PROFILE="${SWITCH_LAB_PROFILE:-safe}"

START=$(date +%s.%N)
setsid bash "$LAB/scripts/run-headless.sh" >"$LAB/logs/m1-emu.log" 2>&1 < /dev/null &
PID=$!
echo "pid=$PID start=$(date -Iseconds)" > "$OUT"

deadline=$(( $(date +%s) + 90 ))
while [ "$(date +%s)" -lt "$deadline" ]; do
    if ! kill -0 "$PID" 2>/dev/null; then
        echo "morreu antes da telemetria" >> "$OUT"
        break
    fi
    if grep -aq 'HeadlessFrame' "$LAB/logs/m1-emu.log" 2>/dev/null; then
        break
    fi
    sleep 1
done

# deixa aquecer shader e coletar pelo menos 2 janelas de telemetria
sleep "$RUN_SECONDS"

if kill -0 "$PID" 2>/dev/null; then
    RSS=$(awk '/^VmRSS:/{print $2}' /proc/$PID/status 2>/dev/null)
    HWM=$(awk '/^VmHWM:/{print $2}' /proc/$PID/status 2>/dev/null)
    THR=$(awk '/^Threads:/{print $2}' /proc/$PID/status 2>/dev/null)
    PSS=$(awk '/^Pss:/{print $2}' /proc/$PID/smaps_rollup 2>/dev/null)
    CPU=$(awk '{print $14+$15}' /proc/$PID/stat 2>/dev/null)
    echo "rss_kb=${RSS:-?} hwm_kb=${HWM:-?} pss_kb=${PSS:-?} threads=${THR:-?} cpu_jiffies=${CPU:-?}" >> "$OUT"
    kill -TERM "$PID" 2>/dev/null
    for _ in $(seq 1 100); do
        kill -0 "$PID" 2>/dev/null || break
        sleep 0.1
    done
    if kill -0 "$PID" 2>/dev/null; then
        echo "sigterm_timeout=1" >> "$OUT"
        kill -KILL "$PID" 2>/dev/null
    else
        echo "sigterm_timeout=0" >> "$OUT"
    fi
    wait "$PID" 2>/dev/null
    RC=$?
    echo "exit_code=$RC" >> "$OUT"
else
    wait "$PID" 2>/dev/null
    echo "exit_code=$?" >> "$OUT"
fi

END=$(date +%s.%N)
echo "wall_s=$(awk -v a="$START" -v b="$END" 'BEGIN{printf "%.1f", b-a}')" >> "$OUT"
echo "--- frames ---" >> "$OUT"
grep -a 'HeadlessFrame' "$LAB/logs/m1-emu.log" | tail -10 >> "$OUT"
echo "--- perf ---" >> "$OUT"
grep -a 'HeadlessPerf' "$LAB/logs/m1-emu.log" | tail -6 >> "$OUT"
echo "--- erros ---" >> "$OUT"
grep -aE 'FORTIFY|Critical|assert|Aborted|Segmentation|host_memory' "$LAB/logs/m1-emu.log" | tail -10 >> "$OUT" || echo "(nenhum)" >> "$OUT"
echo "report=$OUT"
