#!/data/data/com.termux/files/usr/bin/bash

BACKUP_DIR="$HOME/OmniLab/backups"
SOURCE_DIR="$HOME/OmniLab"

mkdir -p "$BACKUP_DIR"

create_backup() {

    local TIMESTAMP
    TIMESTAMP=$(date +%Y%m%d_%H%M%S)

    local ARCHIVE="$BACKUP_DIR/OmniLab_$TIMESTAMP.tar.gz"

    echo "Starting OmniLab backup..."

    if tar -czf "$ARCHIVE" \
        --exclude="OmniLab/backups" \
        -C "$HOME" OmniLab; then

        echo "[SUCCESS] Backup created."
        echo "Location: $ARCHIVE"

        if tar -tzf "$ARCHIVE" >/dev/null 2>&1; then
            echo "[VERIFIED] Archive integrity check passed."
            log_success "Backup verified: $ARCHIVE"
        else
            echo "[ERROR] Archive verification failed."
            log_error "Backup verification failed: $ARCHIVE"
        fi

    else
        echo "[ERROR] Backup creation failed."
        log_error "Backup creation failed."
        return 1
    fi
}
