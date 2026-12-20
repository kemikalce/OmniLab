#!/data/data/com.termux/files/usr/bin/bash

set -E

handle_error() {
    local exit_code=$?

    echo "[ERROR] A command failed."
    echo "Command: $BASH_COMMAND"
    echo "Exit code: $exit_code"
}

trap handle_error ERR

echo "Starting error test..."

ls "$HOME"

echo ""
echo "Testing an invalid command..."

ls /this_folder_does_not_exist

echo ""
echo "This message may not appear."
