#!/data/data/com.termux/files/usr/bin/bash

REPORT_DIR="$HOME/OmniLab/reports"

mkdir -p "$REPORT_DIR"

run_diagnostics() {

    local REPORT="$REPORT_DIR/diagnostic_$(date +%Y%m%d_%H%M%S).txt"

    {
        echo "=================================="
        echo "       OMNILAB SYSTEM REPORT"
        echo "=================================="

        echo ""
        echo "DATE"
        date

        echo ""
        echo "DEVICE ARCHITECTURE"
        uname -m

        echo ""
        echo "KERNEL"
        uname -r

        echo ""
        echo "MEMORY"
        free -h

        echo ""
        echo "STORAGE"
        df -h "$HOME"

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

        echo ""
        echo "WORKSPACE CHECK"

        for folder in python bash web networking ai research projects
        do
            if [ -d "$HOME/OmniLab/$folder" ]; then
                echo "[OK] $folder"
            else
                echo "[MISSING] $folder"
            fi
        done

        echo ""
        echo "END OF REPORT"

    } > "$REPORT"

    echo "Diagnostic report generated:"
    echo "$REPORT"

    log_success "Diagnostic report generated: $REPORT"
}
