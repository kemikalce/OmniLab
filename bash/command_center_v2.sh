#!/data/data/com.termux/files/usr/bin/bash

# OMNILAB COMMAND CENTER V2

source "$HOME/OmniLab/bash/modules/logger.sh"
source "$HOME/OmniLab/bash/modules/diagnostics.sh"

set -E

handle_error() {
    local exit_code=$?
    log_error "Command failed: $BASH_COMMAND | Exit code: $exit_code"
    echo "[ERROR] Operation failed. Check errors.log"
}

trap handle_error ERR

show_header() {
    clear
    echo "=================================="
    echo "       OMNILAB COMMAND CENTER"
    echo "              VERSION 2"
    echo "=================================="
}

system_info() {
    echo ""
    echo "SYSTEM INFORMATION"
    echo "Architecture: $(uname -m)"
    echo "Kernel: $(uname -r)"
    free -h

    log_success "System information retrieved"
}

check_tools() {
    echo ""
    echo "DEVELOPMENT TOOLS"

    for tool in python git bash curl
    do
        if command -v "$tool" >/dev/null 2>&1; then
            echo "[OK] $tool"
            log_success "$tool detected"
        else
            echo "[MISSING] $tool"
            log_error "$tool not installed"
        fi
    done
}

show_logs() {
    echo ""
    echo "RECENT ACTIVITY"
    tail -n 10 "$LOG_FILE"

    echo ""
    echo "RECENT ERRORS"
    if [ -f "$ERROR_FILE" ]; then
        tail -n 10 "$ERROR_FILE"
    else
        echo "No errors recorded."
    fi
}

while true
do
    show_header

    echo ""
    echo "1. System information"
    echo "2. Check development tools"
    echo "3. View activity and errors"
    echo "4. Generate system diagnostic report"
    echo "5. Exit"

    echo ""
    read -r -p "Select an option: " choice

    case "$choice" in
        1)
            system_info
            ;;
        2)
            check_tools
            ;;
        3)
            show_logs
            ;;
        4)
            run_diagnostics
            ;;
        5)
            log_info "Command Center closed"
            echo "Exiting OmniLab..."
             break
            ;;
        *)
            echo "Invalid selection."
            log_error "Invalid menu selection: $choice"
            ;;
    esac

    echo ""
    read -r -p "Press Enter to continue..."
done
