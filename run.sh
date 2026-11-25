#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

echo "正在启动彗星位置计算工具..."
echo
echo "请确保已安装所有依赖项："
echo "pip3 install -r requirements.txt"
echo
echo "启动Web服务器..."
python3 app.py
