#!/bin/bash
cd "$(dirname "$0")"
source .venv/bin/activate
python3 make_epub.py
echo ""
echo "按 Enter 键关闭窗口..."
read
