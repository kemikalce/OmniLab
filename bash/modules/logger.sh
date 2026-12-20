#!/data/data/com.termux/files/usr/bin/bash

LOG_DIR="$HOME/OmniLab/logs"
LOG_FILE="$LOG_DIR/activity.log"
ERROR_FILE="$LOG_DIR/errors.log"

mkdir -p "$LOG_DIR"

log_info() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [INFO] $*" >> "$LOG_FILE"
}

log_success() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [SUCCESS] $*" >> "$LOG_FILE"
}

log_error() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [ERROR] $*" >> "$ERROR_FILE"
}
