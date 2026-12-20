
#!/data/data/com.termux/files/usr/bin/bash

# OMNILAB COMMAND CENTER v1

LOG_DIR="$HOME/OmniLab/logs"
LOG_FILE="$LOG_DIR/activity.log"

mkdir -p "$LOG_DIR"

log_event() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE"
}

show_header() {
    clear
    echo "================================"
    echo "       OMNILAB COMMAND CENTER"
    echo "================================"
}

system_info() {
    echo ""
    echo "DEVICE INFORMATION"
    echo "Architecture: $(uname -m)"
    echo "Kernel: $(uname -r)"
    echo "Memory:"
    free -h
    log_event "System information requested"
}

check_tools() {
    echo ""
    echo "DEVELOPMENT TOOLS"

    for tool in python git bash curl
    do
        if command -v "$tool" >/dev/null 2>&1; then
            echo "[OK] $tool"
        else
            echo "[MISSING] $tool"
        fi
    done

    log_event "Development tools checked"
}

show_projects() {
    echo ""
    echo "OMNILAB PROJECTS"
    ls -la "$HOME/OmniLab"
    log_event "Workspace inspected"
}

show_logs() {
    echo ""
    echo "ACTIVITY LOG"

    if [ -f "$LOG_FILE" ]; then
        tail -n 20 "$LOG_FILE"
    else
        echo "No activity recorded."
    fi
}

while true
do
    show_header

    echo ""
    echo "1. System information"
    echo "2. Check development tools"
    echo "3. View projects"
    echo "4. View activity logs"
    echo "5. Exit"

    echo ""
    read -r -p "Select an option: " choice

    case "$choice" in
        1) system_info ;;
        2) check_tools ;;
        3) show_projects ;;
        4) show_logs ;;
        5)
            log_event "Command Center closed"
            echo "Exiting OmniLab..."
            break
            ;;
        *)
            echo "Invalid selection."
            log_event "Invalid menu selection"
            ;;
    esac

    echo ""
    read -r -p "Press Enter to continue..."
done
