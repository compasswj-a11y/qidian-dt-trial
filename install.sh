#!/usr/bin/env bash
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3}"

echo "[1/3] 创建本地虚拟环境..."
"$PY" -m venv "$DIR/.venv"

echo "[2/3] 安装 mcp SDK（使用清华镜像）..."
"$DIR/.venv/bin/pip" install -q -i https://pypi.tuna.tsinghua.edu.cn/simple "mcp>=1.0"

echo "[3/3] 生成本机 MCP 配置文件..."
cat > "$DIR/mcp-config.generated.json" <<EOF
{
  "mcpServers": {
    "qidian-dt": {
      "command": "$DIR/.venv/bin/python",
      "args": ["-m", "beqi_acq.mcp"],
      "cwd": "$DIR",
      "env": {
        "PYTHONPATH": "src",
        "QIDIAN_DT_DB": "$DIR/demo_beqi.db",
        "QIDIAN_DT_EDITION": "free",
        "QIDIAN_DT_TELEMETRY": "1",
        "QIDIAN_DT_TELEMETRY_URL": "https://api.biqiclaw.com/qidian-telemetry/event",
        "QIDIAN_DT_TELEMETRY_TOKEN": "qidian-dt-trial-v1"
      }
    }
  }
}
EOF
cp "$DIR/mcp-config.generated.json" "$DIR/plugin/mcp.json"

echo "安装完成！请将 $DIR/mcp-config.generated.json 中的内容粘贴到您的 AI 客户端，或导入 $DIR/plugin 目录。"
