#!/usr/bin/env bash
# Restore every .mbz in $STAGING_DIR into Moodle, collect logs + summary.
#
# Drops restored courses into the "ClaudeTest" category for manual UI
# validation. Uses a read-only bind mount (added once to moodle-docker's
# local.yml) so the staging dir is visible inside the container as /mbz
# without any docker cp.
#
# Env (with defaults):
#   CONTAINER=moodle-docker-webserver-1
#   STAGING_DIR=exports/_staging
#   WORKERS=2
#   MOODLE_DOCKER_DIR=${HOME}/moodle-docker
#   MOODLE_DOCKER_WWWROOT=${HOME}/moodle
#   MOODLE_DOCKER_DB=pgsql
set -euo pipefail

CONTAINER=${CONTAINER:-moodle-docker-webserver-1}
WORKERS=${WORKERS:-2}
MOODLE_DOCKER_DIR=${MOODLE_DOCKER_DIR:-${HOME}/moodle-docker}
MOODLE_DOCKER_WWWROOT=${MOODLE_DOCKER_WWWROOT:-${HOME}/moodle}
MOODLE_DOCKER_DB=${MOODLE_DOCKER_DB:-pgsql}

ROOT=$(cd "$(dirname "$0")/.." && pwd)
STAGING_DIR=${STAGING_DIR:-$ROOT/exports/_staging}
OUTDIR=$ROOT/cli_restore_test
LOGDIR=$OUTDIR/logs
SUMMARY=$OUTDIR/SUMMARY.md
LOCAL_YML=$MOODLE_DOCKER_DIR/local.yml
MOUNT_LINE='      - "'"$STAGING_DIR"':/mbz:ro"'

mkdir -p "$LOGDIR"

log() { printf "[%s] %s\n" "$(date +%H:%M:%S)" "$*"; }

# --- Phase 0: bind-mount staging into container -------------------------

phase0_mount() {
  if docker exec "$CONTAINER" test -d /mbz 2>/dev/null \
     && docker exec "$CONTAINER" test -f "/mbz/$(basename "$(ls "$STAGING_DIR"/*.mbz | head -1)")" 2>/dev/null; then
    log "phase 0: /mbz already mounted in $CONTAINER, skipping recompose"
    return 0
  fi

  log "phase 0: appending bind mount to $LOCAL_YML (if missing)"
  if ! grep -qF "$STAGING_DIR:/mbz:ro" "$LOCAL_YML"; then
    # Insert after the moodledata volume line so the new entry is in the
    # webserver.volumes block. macOS sed -i requires the '' arg.
    sed -i '' "/moodledata:\/var\/www\/moodledata/a\\
$MOUNT_LINE
" "$LOCAL_YML"
    log "phase 0: added '$MOUNT_LINE'"
  else
    log "phase 0: line already present in local.yml"
  fi

  log "phase 0: docker compose down (named volumes preserved)"
  ( cd "$MOODLE_DOCKER_DIR" \
    && MOODLE_DOCKER_WWWROOT="$MOODLE_DOCKER_WWWROOT" \
       MOODLE_DOCKER_DB="$MOODLE_DOCKER_DB" \
       ./bin/moodle-docker-compose down )

  log "phase 0: docker compose up -d"
  ( cd "$MOODLE_DOCKER_DIR" \
    && MOODLE_DOCKER_WWWROOT="$MOODLE_DOCKER_WWWROOT" \
       MOODLE_DOCKER_DB="$MOODLE_DOCKER_DB" \
       ./bin/moodle-docker-compose up -d )

  log "phase 0: waiting for webserver to come up..."
  for _ in $(seq 1 60); do
    if docker exec "$CONTAINER" php -r 'require "/var/www/html/config.php"; echo "ok";' 2>/dev/null | grep -q ok; then
      log "phase 0: webserver is ready"
      break
    fi
    sleep 2
  done

  if ! docker exec "$CONTAINER" test -d /mbz; then
    log "ERROR: /mbz not mounted after recompose"
    exit 1
  fi
  log "phase 0: /mbz mount verified"
}

# --- Phase 1: setup (category, disk check, smoke test) ------------------

phase1_setup() {
  log "phase 1: looking up or creating ClaudeTest category"
  CATID=$(docker exec "$CONTAINER" php -r '
define("CLI_SCRIPT", true);
require("/var/www/html/config.php");
global $DB;
$name = "ClaudeTest";
$cat = $DB->get_record("course_categories", ["name" => $name]);
if ($cat) {
  echo $cat->id;
} else {
  $newcat = core_course_category::create(["name" => $name, "parent" => 0]);
  echo $newcat->id;
}
' 2>/dev/null)
  if [[ -z "$CATID" || ! "$CATID" =~ ^[0-9]+$ ]]; then
    log "ERROR: failed to create/find ClaudeTest category (got '$CATID')"
    exit 1
  fi
  log "phase 1: ClaudeTest categoryid=$CATID"
  echo "$CATID" > "$OUTDIR/.catid"

  log "phase 1: moodledata disk space"
  docker exec "$CONTAINER" df -h /var/www/moodledata | tee "$OUTDIR/.df_pre"

  # Build sorted work list: small files first, three giants last.
  mapfile -t ALL_MBZ < <(ls -lS "$STAGING_DIR"/*.mbz | awk '{print $NF}' | tac)
  CIDS=()
  for f in "${ALL_MBZ[@]}"; do
    CIDS+=("$(basename "$f" .mbz)")
  done
  log "phase 1: work list: ${#CIDS[@]} courses (small→large)"

  # Smoke test the smallest mbz before launching the pool.
  local first=${CIDS[0]}
  log "phase 1: smoke test on $first.mbz (smallest)"
  if ! run_one "$first"; then
    log "ERROR: smoke test failed for $first; check $LOGDIR/$first.log"
    tail -30 "$LOGDIR/$first.log"
    exit 1
  fi
  log "phase 1: smoke test passed"
}

# --- Phase 2: parallel restores -----------------------------------------

# Per-course worker. Captures stdout+stderr to <cid>.log, exit to <cid>.exit.
run_one() {
  local cid=$1
  local started=$(date +%s)
  echo "started $cid"
  set +e
  docker exec --user www-data "$CONTAINER" \
    php /var/www/html/admin/cli/restore_backup.php \
      --file=/mbz/${cid}.mbz \
      --categoryid="$CATID" \
      --showdebugging \
    > "$LOGDIR/${cid}.log" 2>&1
  local rc=$?
  set -e
  echo "$rc" > "$LOGDIR/${cid}.exit"
  local elapsed=$(($(date +%s) - started))
  echo "finished $cid exit=$rc elapsed=${elapsed}s"
  return $rc
}
export -f run_one log

phase2_run() {
  local remaining=("${CIDS[@]:1}")  # skip the smoke-tested course
  log "phase 2: launching $WORKERS-way pool over ${#remaining[@]} remaining courses"
  export CONTAINER LOGDIR CATID
  printf "%s\n" "${remaining[@]}" \
    | xargs -P "$WORKERS" -n 1 -I{} bash -c 'run_one "$@" || true' _ {}
  log "phase 2: pool drained"
}

# --- Phase 3: summary report --------------------------------------------

phase3_summary() {
  log "phase 3: writing $SUMMARY"
  local ok=0 fail=0 warn=0
  local fails=()
  local warns=()
  for cid in "${CIDS[@]}"; do
    local rc
    rc=$(<"$LOGDIR/${cid}.exit")
    if [[ "$rc" != "0" ]]; then
      fail=$((fail+1))
      fails+=("$cid")
    elif grep -qE "Warning:|Notice:|Strict:|Debugging:|Exception:" "$LOGDIR/${cid}.log" 2>/dev/null; then
      warn=$((warn+1))
      warns+=("$cid")
    else
      ok=$((ok+1))
    fi
  done

  {
    echo "# Restore test summary"
    echo
    echo "- Total courses: ${#CIDS[@]}"
    echo "- OK: $ok"
    echo "- WARN-ONLY: $warn"
    echo "- FAIL: $fail"
    echo
    if (( ${#fails[@]} )); then
      echo "## Failed courses"
      for cid in "${fails[@]}"; do
        echo
        echo "### $cid (exit $(<"$LOGDIR/${cid}.exit"))"
        echo '```'
        tail -30 "$LOGDIR/${cid}.log"
        echo '```'
      done
      echo
    fi
    if (( ${#warns[@]} )); then
      echo "## Warning-only courses"
      printf -- '- %s\n' "${warns[@]}"
      echo
    fi
    echo "## Top warning patterns (across all logs)"
    echo '```'
    cat "$LOGDIR"/*.log 2>/dev/null \
      | grep -E "Warning:|Notice:|Strict:|Debugging:|Exception:" \
      | sed -E 's/[0-9]+/N/g; s|/[^ ]+|/P|g' \
      | sort | uniq -c | sort -rn | head -30
    echo '```'
  } > "$SUMMARY"
  log "phase 3: summary written"
  echo
  cat "$SUMMARY"
}

# --- main ---------------------------------------------------------------

phase0_mount
phase1_setup
phase2_run
phase3_summary
