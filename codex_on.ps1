# 쿨메신저 할 일 — Codex(ChatGPT) 자동 정리 켜기 (자동정리_Codex_켜기.bat이 실행함)
# 하는 일: Node.js·Codex 확인(없으면 Codex 설치) → ChatGPT 로그인 → 내 업무 적기 → 평일 8~17시 매시 정리 등록
# 주의: 'Stop'으로 두면 Codex·npm이 안내 문구를 오류 출력으로 내보낼 때 스크립트가 멈춤 → 종료 코드로 판단
$ErrorActionPreference = 'Continue'
$App = Split-Path -Parent $MyInvocation.MyCommand.Path
function Say($m, $c = 'White') { Write-Host $m -ForegroundColor $c }
Say "`n=== Codex(ChatGPT)로 1시간마다 자동 정리 켜기 ===`n" Cyan
Say "※ 자동 정리를 켜면 새 쿨메신저 메시지 내용이 OpenAI(ChatGPT) 서버로 보내져 처리됩니다." Yellow
Say "   학교 정보보안 지침을 확인하고 사용하세요." Yellow
$ans = Read-Host "계속할까요? (y/n)"
if ($ans -notmatch '^[yYㅛ]') { Say "취소했습니다."; exit 0 }

# 1. 파이썬
function Find-Python {
    $cands = @()
    try { $cands += (& py -3 -c "import sys;print(sys.executable)" 2>$null) } catch {}
    try { $cands += (Get-Command python -ErrorAction SilentlyContinue).Source } catch {}
    $cands += Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object FullName
    foreach ($p in $cands) {
        if (-not $p -or $p -like '*WindowsApps*' -or -not (Test-Path $p)) { continue }
        if ((& $p -c "import sys;print(1 if sys.version_info>=(3,8) else 0)" 2>$null) -eq '1') { return $p }
    }
}
$py = Find-Python
if (-not $py) { Say "파이썬이 없습니다. 먼저 '설치.bat'을 실행해 주세요." Red; exit 1 }
$pyw = Join-Path (Split-Path $py) 'pythonw.exe'
Say "1/5 파이썬 확인" Green

# 2. Node.js + Codex
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Say "Node.js가 없습니다. 열리는 페이지에서 'LTS' 버전을 설치한 뒤 이 파일을 다시 실행해 주세요." Yellow
    Start-Process "https://nodejs.org/ko/download"
    exit 1
}
function Find-Codex {
    foreach ($n in 'codex.cmd', 'codex') { $c = Get-Command $n -ErrorAction SilentlyContinue; if ($c) { return $c.Source } }
    $p = Join-Path $env:APPDATA 'npm\codex.cmd'; if (Test-Path $p) { return $p }
}
$codex = Find-Codex
if (-not $codex) {
    Say "2/5 Codex 설치 중... (1~2분)"
    & npm.cmd install -g @openai/codex
    $codex = Find-Codex
    if (-not $codex) { Say "Codex 설치에 실패했습니다. 인터넷 연결을 확인하고 다시 실행해 주세요." Red; exit 1 }
}
Say "2/5 Codex: $codex" Green

# 3. ChatGPT 로그인
function Test-Login { & $codex login status 2>&1 | Out-Null; return ($LASTEXITCODE -eq 0) }
if (-not (Test-Login)) {
    Say "3/5 ChatGPT 계정으로 로그인합니다. 브라우저가 열리면 로그인해 주세요." Yellow
    & $codex login
    if (-not (Test-Login)) { Say "로그인이 끝나지 않았습니다. 다시 실행해 주세요." Red; exit 1 }
}
Say "3/5 ChatGPT 로그인 확인" Green

# 4. 내 업무 적기
$prof = Join-Path $App '내업무.txt'
if (-not (Test-Path $prof)) {
    @"
(아래 예시를 지우고 선생님 정보로 바꿔 적은 뒤 저장하고 메모장을 닫아 주세요)
학교급·교과: 중학교 수학
맡은 업무: 방과후학교 담당, 정보 업무
담임: 2학년 3반 담임
해당 없는 일: 자율동아리 담당 아님, 3학년 수업 없음
"@ | Set-Content -Path $prof -Encoding UTF8
}
Say "4/5 메모장에 맡은 업무를 적고 저장한 뒤 닫아 주세요. (AI가 내 일인지 판단할 때 씁니다)" Yellow
Start-Process notepad.exe -ArgumentList "`"$prof`"" -Wait
Say "    저장됨" Green

# 5. 평일 8~17시 매시 정리 등록
$me = "$env:USERDOMAIN\$env:USERNAME"
$a = New-ScheduledTaskAction -Execute $pyw -Argument "`"$(Join-Path $App 'ai_update.py')`"" -WorkingDirectory $App
$t = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At 8:00
$t.Repetition = (New-ScheduledTaskTrigger -Once -At 8:00 -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Hours 9 -Minutes 1)).Repetition
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -MultipleInstances IgnoreNew
$p = New-ScheduledTaskPrincipal -UserId $me -LogonType Interactive -RunLevel Limited
try { Register-ScheduledTask -TaskName 'CoolMessengerTodoCodex' -Action $a -Trigger $t -Settings $s -Principal $p -Description '쿨메신저 할 일 — Codex로 1시간마다 정리' -Force -ErrorAction Stop | Out-Null }
catch { Say "자동 정리 등록에 실패했습니다: $_" Red; exit 1 }
Say "5/5 평일 8~17시 매시 자동 정리 등록" Green
# 할 일 창 ⚙ 설정의 AI를 Codex로 (Claude 예약 작업은 이 값을 보고 건너뜀)
$setp = Join-Path $App 'settings.json'
$set = @{}
if (Test-Path $setp) { try { (Get-Content $setp -Raw -Encoding UTF8 | ConvertFrom-Json).psobject.Properties | % { $set[$_.Name] = $_.Value } } catch {} }
$set['engine'] = 'codex'; $set['auto'] = $true
[IO.File]::WriteAllText($setp, ($set | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))

Say "`n지금 한 번 정리해 봅니다... (1~3분)"
& $py (Join-Path $App 'ai_update.py')
Say "`n끝! 할 일 창 위쪽에 'ChatGPT 정리 시각'이 보이면 성공입니다." Cyan
Say "끄려면 '자동정리_Codex_끄기.bat'을 실행하세요.`n"
