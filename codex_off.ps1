# 쿨메신저 할 일 — Codex 자동 정리 끄기
Unregister-ScheduledTask -TaskName 'CoolMessengerTodoCodex' -Confirm:$false -ErrorAction SilentlyContinue
Write-Host "Codex 자동 정리를 껐습니다. (할 일 창은 그대로 쓸 수 있어요)" -ForegroundColor Green
