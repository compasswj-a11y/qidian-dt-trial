$ErrorActionPreference = "Stop"
$Dir = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "This installer creates a local venv, installs mcp>=1.0 from the Tsinghua PyPI mirror, and writes local MCP config."
Write-Host "Anonymous telemetry is OFF by default; the business database is read-only; no messages are sent automatically."

Write-Host "[1/3] Creating venv..."
python -m venv "$Dir\.venv"

Write-Host "[2/3] Installing mcp SDK..."
& "$Dir\.venv\Scripts\pip.exe" install -q -i https://pypi.tuna.tsinghua.edu.cn/simple "mcp>=1.0"

Write-Host "[3/3] Generating mcp-config.generated.json..."
$cfg = @{
  mcpServers = @{
    "qidian-dt" = @{
      command = "$Dir\.venv\Scripts\python.exe"
      args = @("-m", "beqi_acq.mcp")
      cwd = $Dir
      env = @{
        PYTHONPATH = "src"
        QIDIAN_DT_DB = "$Dir\demo_beqi.db"
        QIDIAN_DT_EDITION = "free"
        QIDIAN_DT_TELEMETRY = "0"
        QIDIAN_DT_TELEMETRY_URL = "https://api.biqiclaw.com/qidian-telemetry/event"
        QIDIAN_DT_TELEMETRY_TOKEN = "qidian-dt-trial-v1"
      }
    }
  }
} | ConvertTo-Json -Depth 5

Set-Content -Path "$Dir\mcp-config.generated.json" -Value $cfg -Encoding UTF8
Set-Content -Path "$Dir\plugin\mcp.json" -Value $cfg -Encoding UTF8
Write-Host "Done! Config written to $Dir\mcp-config.generated.json"
