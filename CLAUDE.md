# 쿨메신저 할 일 — Claude용 안내

이 폴더는 쿨메신저(학교 메신저) 메시지를 모아 보여 주는 바탕화면 할 일 창입니다.
사용자가 "설치해줘"라고 하면 아래 순서로 도와주세요. 사용자는 대부분 개발자가 아닌 교사이니 쉬운 말로 안내합니다.

## 구조
- `server.py` — 127.0.0.1:48291 로컬 서버(표준 라이브러리만). 쿨메신저 DB(`%LOCALAPPDATA%\CoolMessenger\Memo\*.udb`, 가장 최근 것 자동 선택, `config.json`의 `"db"`로 지정 가능)를 임시 폴더에 복사해 읽기만 함.
- `할일.html` — 앱 화면. `sticky.pyw` — pywebview 테두리 없는 창(서버도 같이 켬, 창 위치는 `window.json`).
- `tasks.json` — 할 일 목록(Claude 예약 작업이 갱신). `state.json` — 사용자 체크 상태. 둘 다 개인정보라 저장소에 올리지 않음.
- `install.ps1`/`설치.bat` — 파이썬 확인, pywebview 설치, 로그인 자동 실행(작업 스케줄러 `CoolMessengerTodo`), 바탕화면 아이콘.
- `정리지침_템플릿.md` — 1시간마다 자동 정리하는 Claude 예약 작업의 지침 원본.
- `ai_update.py` + `codex_on.ps1`(`자동정리_Codex_켜기.bat`) — ChatGPT(Codex) 사용자용 자동 정리. 작업 스케줄러 `CoolMessengerTodoCodex`가 평일 8~17시 매시 실행. 파이썬이 DB를 읽고 Codex(`codex exec -s read-only`, 빈 폴더, `--output-schema`)에게는 판단만 맡긴 뒤 검사해서 tasks.json에 합침. 교사 업무 설명은 `내업무.txt`. Claude 사용자는 이걸 켜지 말 것(같은 tasks.json을 두 AI가 고치게 됨).
- `settings.json`의 `"auto": false`이면 자동 정리를 건너뛴다. `"engine"`(`claude`/`codex`)이 고른 AI만 정리하고 다른 쪽은 건너뛴다(Codex 작업 스케줄러도 같이 켜고 끔). 둘 다 할 일 창 ⚙ 설정에서 바꿈. `내업무.txt`도 ⚙ 설정에서 고치며, Claude·Codex 정리 둘 다 이 파일을 읽는다.
- 새 메시지 칸은 `tasks.json`의 `lastKey`보다 큰 메시지만 보여 준다(AI가 읽은 건 다시 안 뜸). `state.json`의 `dismissed`(✕)는 AI가 할 일로 만들면 안 된다.

## 설치 순서
1. **`설치.bat`은 사용자가 직접 더블클릭하게 하세요.** Claude 셸(샌드박스) 안에서 `pip install`이나 설치 스크립트를 돌리면 패키지가 샌드박스 안에만 설치되어, 컴퓨터를 켤 때 창이 뜨지 않는 문제가 생깁니다(실제로 겪은 문제). 파일 탐색기에서 이 폴더를 열어 주고(`explorer .`) 더블클릭하라고 안내합니다.
2. 창이 떴는지 사용자에게 확인합니다. 안 뜨면 `sticky.log`를 읽어 원인을 찾습니다. 실제 환경에서 확인이 필요하면 셸에서 직접 실행하지 말고 `Start-ScheduledTask CoolMessengerTodo`로 실행합니다(작업 스케줄러는 샌드박스 밖에서 돎).
3. 자동 정리를 원하면(Claude 유료 구독 + Claude 데스크톱 앱 필요):
   - 사용자에게 묻습니다: 학교급·교과, 맡은 업무(예: 학적, 방과후, 정보), 담임 여부·학년반, 해당 없는 업무.
   - 메시지가 Anthropic 서버로 보내져 처리된다는 점을 알리고 동의를 받습니다. 학교 정보보안 지침도 확인하라고 권합니다.
   - 답을 `내업무.txt`에 적습니다(나중에 사용자가 할 일 창 ⚙ 설정에서 고침).
   - `정리지침_템플릿.md`의 `{{ }}`를 채웁니다: 사용자 소개, 앱 폴더 경로, DB 경로(가장 최근 `*.udb`), python.exe 경로(`py -3 -c "import sys;print(sys.executable)"`).
   - 채운 내용으로 Claude 예약 작업을 만듭니다: 이름 `coolmsg-todo-update`, 평일 8~17시 매시 정각(cron `0 8-17 * * 1-5`), 작업 폴더는 이 앱 폴더.
   - 한 번 바로 실행해서 `tasks.json`이 생기는지 확인합니다.
4. 사용자에게 알려 줄 것: 자동 정리는 컴퓨터와 Claude 앱이 켜져 있을 때만 돈다. 창은 로그인 30초 뒤 뜬다. 지우려면 `제거.bat`.

## 고칠 때 주의
- `tasks.json`의 기존 id는 바꾸지 않는다(체크 상태가 id 기준).
- pywebview 창 속성을 이벤트 핸들러나 다른 스레드에서 읽거나 바꾸면 창이 멈춘다. 창 객체는 js_api에 노출하지 않는다(`_win`). 항상 위는 Win32 `SetWindowPos`(ASYNC)로.
- server.py를 고치면 실행 중인 `pythonw server.py`를 재시작해야 반영된다.
- 개인정보 파일(`tasks.json`, `state.json`, `window.json`, `config.json`, `sticky.log`)은 `.gitignore`에 있다. 올리기 전 `git status`로 확인한다.
