# AI Novel Generator - 一键启动脚本
# 用法: .\run.ps1
# 或: powershell -ExecutionPolicy Bypass -File .\run.ps1

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$VenvPython = Join-Path $ScriptDir ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    Write-Host "[!] .venv 不存在，正在创建..." -ForegroundColor Yellow
    & python -m venv "$ScriptDir\.venv"
    & $VenvPython -m pip install --upgrade pip
    & $VenvPython -m pip install -r (Join-Path $ScriptDir "requirements.txt")
    & $VenvPython -m pip install google-generativeai nltk
    Write-Host "[+] venv 创建完成" -ForegroundColor Green
}

Write-Host "[+] 启动 AI Novel Generator..." -ForegroundColor Cyan
& $VenvPython (Join-Path $ScriptDir "main.py")
