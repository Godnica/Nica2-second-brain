# lib.sh - shared helpers for run-agent.sh and run-command.sh (sourced, not executed).
#
# VAULT is the repository root, found from this file's location: no hard-coded paths.
# Outputs land in output/agents/<name>/YYYY-MM-DD-HHMM.md, the run log in output/agents/runs.log.
# If .env defines SECOND_BRAIN_NOTIFY_CMD, the final text of every run is piped to that command
# (e.g. a script that sends it by email or to a phone); otherwise nothing leaves the machine.

VAULT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT_ROOT="$VAULT/output/agents"
RUN_LOG="$OUT_ROOT/runs.log"
mkdir -p "$OUT_ROOT"

# claude is often installed in ~/.local/bin, which cron does not have on its PATH
export PATH="$HOME/.local/bin:$PATH"

if [[ -f "$VAULT/.env" ]]; then
    set -a; source "$VAULT/.env"; set +a
fi

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [$RUNNER:$$] $1" | tee -a "$RUN_LOG" >&2
}

# run_claude <name> <claude args...>: runs claude -p in the vault, saves the final text, notifies.
run_claude() {
    local name="$1"; shift
    local dir="$OUT_ROOT/$name"
    local out="$dir/$(date +%F-%H%M).md"
    mkdir -p "$dir"
    log "=== start: $name ==="
    (cd "$VAULT" && claude -p --output-format text --max-turns "${SECOND_BRAIN_MAX_TURNS:-40}" "$@" < /dev/null) \
        > "$out" 2>>"$RUN_LOG"
    local code=$?
    if [[ $code -eq 0 ]]; then
        log "OK: $name -> ${out#$VAULT/}"
        cat "$out"
    else
        log "ERROR: $name exited $code"
        echo "❌ $name failed (exit $code), see output/agents/runs.log" > "$out"
    fi
    if [[ -n "${SECOND_BRAIN_NOTIFY_CMD:-}" ]]; then
        bash -c "$SECOND_BRAIN_NOTIFY_CMD" < "$out" >>"$RUN_LOG" 2>&1 || log "WARN: notify command failed"
    fi
    return $code
}
