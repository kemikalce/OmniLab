
#!/data/data/com.termux/files/usr/bin/bash

clear

echo "=================================="
echo "      OMNILAB ADVANCED MONITOR"
echo "=================================="

echo ""
echo "[1] SYSTEM INFORMATION"

echo "Architecture: $(uname -m)"
echo "Kernel: $(uname -r)"
echo "Date: $(date)"

echo ""
echo "[2] MEMORY ANALYSIS"

MEMORY=$(free -m | awk '/^Mem:/ {print $2}')
AVAILABLE=$(free -m | awk '/^Mem:/ {print $7}')

echo "Total RAM: ${MEMORY} MB"
echo "Available RAM: ${AVAILABLE} MB"

if [ "$AVAILABLE" -lt 300 ]; then
    echo "WARNING: Low available memory!"
else
    echo "Memory status: Acceptable"
fi

echo ""
echo "[3] STORAGE ANALYSIS"

DISK=$(df -P "$HOME" | awk 'NR==2 {print $5}')
echo "Storage usage: $DISK"

PERCENT=${DISK%\%}

if [ "$PERCENT" -gt 90 ]; then
    echo "WARNING: Storage almost full!"
else
    echo "Storage status: Acceptable"
fi

echo ""
echo "[4] WORKSPACE ANALYSIS"

for folder in python bash web networking ai research projects
do
    if [ -d "$HOME/OmniLab/$folder" ]; then
        echo "[OK] $folder"
    else
        echo "[MISSING] $folder"
    fi
done

echo ""
echo "[5] PYTHON ENVIRONMENT"

if command -v python >/dev/null 2>&1; then
    echo "Python: $(python --version 2>&1)"
else
    echo "WARNING: Python is missing"
fi

echo ""
echo "[6] GIT ENVIRONMENT"

if command -v git >/dev/null 2>&1; then
    echo "Git: $(git --version)"
else
    echo "WARNING: Git is missing"
fi

echo ""
echo "=================================="
echo "       ANALYSIS COMPLETE"
echo "=================================="
