#!/data/data/com.termux/files/usr/bin/bash

echo "================================"
echo "       OMNILAB SYSTEM MONITOR"
echo "================================"

echo ""
echo "Date:"
date

echo ""
echo "Architecture:"
uname -m

echo ""
echo "Memory:"
free -h

echo ""
echo "Storage:"
df -h "$HOME"

echo ""
echo "Current directory:"
pwd

echo ""
echo "================================"
echo "       REPORT COMPLETE"
echo "================================"
