"""
K-apt 백그라운드 데몬 프로세스 안전 종료 스크립트
"""

import sys
import os
import subprocess

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

print("🔍 K-apt 실시간 감시 프로세스 검색 및 종료 중...")

ps_cmd = (
    "Get-CimInstance Win32_Process | "
    "Where-Object { $_.CommandLine -like '*main.py*--daemon*' } | "
    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Output $_.ProcessId }"
)

try:
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True)
    killed_pids = [line.strip() for line in res.stdout.strip().split("\n") if line.strip()]
    if killed_pids:
        print(f"✅ 실행 중이던 감시 프로세스(PID: {', '.join(killed_pids)})를 성공적으로 종료했습니다.")
    else:
        print("ℹ️ 현재 실행 중인 K-apt 실시간 감시 프로세스가 없습니다.")
except Exception as e:
    print(f"❌ 종료 중 오류 발생: {e}")
