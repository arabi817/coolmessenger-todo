# 쿨메신저 할 일 — 설치 스크립트 (설치.bat이 실행함)
# 하는 일: 파이썬 확인 → 화면 부품(pywebview) 설치 → 로그인 때 자동 실행 등록 → 바탕화면 아이콘 → 앱 실행
$ErrorActionPreference = 'Stop'
$App = Split-Path -Parent $MyInvocation.MyCommand.Path
function Say($m, $c = 'White') { Write-Host $m -ForegroundColor $c }
Say "`n=== 쿨메신저 할 일 설치 ===`n" Cyan

# 1. 파이썬 찾기 (3.8 이상)
function Find-Python {
    $cands = @()
    try { $cands += (& py -3 -c "import sys;print(sys.executable)" 2>$null) } catch {}
    try { $cands += (Get-Command python -ErrorAction SilentlyContinue).Source } catch {}
    $cands += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object FullName
    $cands += Get-ChildItem "$env:ProgramFiles\Python3*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName
    foreach ($p in $cands) {
        if (-not $p -or $p -like '*WindowsApps*' -or -not (Test-Path $p)) { continue }
        $ok = & $p -c "import sys;print(1 if sys.version_info>=(3,8) else 0)" 2>$null
        if ($ok -eq '1') { return $p }
    }
    return $null
}
$py = Find-Python
if (-not $py) {
    Say "파이썬이 없습니다. 열리는 페이지에서 Python을 설치한 뒤 이 파일을 다시 실행해 주세요." Yellow
    Say "(설치 첫 화면에서 'Add python.exe to PATH'에 체크하세요)" Yellow
    Start-Process "https://www.python.org/downloads/"
    exit 1
}
$pyw = Join-Path (Split-Path $py) 'pythonw.exe'
Say "1/5 파이썬: $py" Green

# 2. 화면 부품 설치
Say "2/5 화면 부품(pywebview) 설치 중... (1~2분)"
& $py -m pip install --user --disable-pip-version-check -q "pywebview>=6,<7"
& $py -c "import webview" 2>$null
if ($LASTEXITCODE -ne 0) { Say "pywebview 설치에 실패했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요." Red; exit 1 }
Say "    설치 완료" Green

# 3. 쿨메신저 메시지 파일 확인
$memo = Join-Path $env:LOCALAPPDATA 'CoolMessenger\Memo'
$db = Get-ChildItem "$memo\*.udb" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($db) { Say "3/5 쿨메신저 메시지 파일: $($db.Name)" Green }
else { Say "3/5 쿨메신저 메시지 파일을 찾지 못했습니다($memo). 쿨메신저에 로그인한 뒤 다시 실행해 주세요." Yellow }

# 4. 로그인할 때 자동 실행 (윈도우 작업 스케줄러)
$sticky = Join-Path $App 'sticky.pyw'
$me = "$env:USERDOMAIN\$env:USERNAME"
$a = New-ScheduledTaskAction -Execute $pyw -Argument "`"$sticky`" --startup" -WorkingDirectory $App
$t = New-ScheduledTaskTrigger -AtLogOn -User $me; $t.Delay = 'PT30S'
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
$p = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'CoolMessengerTodo' -Action $a -Trigger $t -Settings $s -Principal $p -Description '쿨메신저 할 일 창을 로그인 때 켬' -Force | Out-Null
Say "4/5 컴퓨터 켤 때 자동 실행 등록" Green

# 5. 바탕화면 아이콘
$ws = New-Object -ComObject WScript.Shell
foreach ($lnk in @((Join-Path ([Environment]::GetFolderPath('Desktop')) '쿨메신저 할 일.lnk'), (Join-Path $App '할일 창 열기.lnk'))) {
    $sc = $ws.CreateShortcut($lnk)
    $sc.TargetPath = $pyw; $sc.Arguments = "`"$sticky`""; $sc.WorkingDirectory = $App
    $sc.IconLocation = (Join-Path $App 'icon.ico') + ',0'; $sc.Description = '쿨메신저 할 일'
    $sc.Save()
}
Say "5/5 바탕화면에 '쿨메신저 할 일' 아이콘 만듦" Green

Start-Process $pyw -ArgumentList "`"$sticky`"" -WorkingDirectory $App
Say "`n설치 끝! 할 일 창이 곧 뜹니다." Cyan
Say "Claude로 1시간마다 자동 정리를 쓰려면 README.md의 '자동 정리 켜기'를 보세요.`n"
