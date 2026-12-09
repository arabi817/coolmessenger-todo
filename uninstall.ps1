# 쿨메신저 할 일 — 제거 (앱 폴더와 파이썬은 그대로 둠)
$App = Split-Path -Parent $MyInvocation.MyCommand.Path
Get-CimInstance Win32_Process -Filter "name like 'pythonw%'" | Where-Object { $_.CommandLine -like "*$App*" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Unregister-ScheduledTask -TaskName 'CoolMessengerTodo' -Confirm:$false -ErrorAction SilentlyContinue
Unregister-ScheduledTask -TaskName 'CoolMessengerTodoCodex' -Confirm:$false -ErrorAction SilentlyContinue
Remove-Item (Join-Path ([Environment]::GetFolderPath('Desktop')) '쿨메신저 할 일.lnk') -ErrorAction SilentlyContinue
Remove-Item (Join-Path $App '할일 창 열기.lnk') -ErrorAction SilentlyContinue
Write-Host "자동 실행과 바탕화면 아이콘을 지웠습니다. 폴더를 지우면 완전히 삭제됩니다." -ForegroundColor Green
Write-Host "Claude 자동 정리를 켰었다면 Claude 앱의 '예약된 작업'에서 'coolmsg-todo-update'도 지워 주세요."
