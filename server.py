"""쿨메신저 할 일 앱 로컬 서버.

- http://127.0.0.1:48291/  → 할일.html
- GET  /api/messages       → 최근 받은 메시지 (쿨메신저 DB 복사본에서 읽음, 할 일 후보 표시)
- GET  /api/tasks          → tasks.json (Claude가 1시간마다 갱신)
- GET/POST /api/state      → state.json (체크 상태, 직접 추가한 항목, 숨긴 메시지)

이 PC 안(127.0.0.1)에서만 열리고, 외부로 아무것도 보내지 않습니다.
쿨메신저 원본 DB는 건드리지 않고 임시 폴더에 복사해서 읽기만 합니다.
"""
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST, PORT = "127.0.0.1", 48291
APP_DIR = os.path.dirname(os.path.abspath(__file__))
MEMO_DIR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "CoolMessenger", "Memo")


def _find_db():
    """쿨메신저 메시지 DB 찾기. config.json의 "db"가 있으면 그걸, 없으면 Memo 폴더의
    *.udb 중 가장 최근에 바뀐 파일(= 지금 로그인한 계정)을 씀."""
    try:
        with open(os.path.join(APP_DIR, "config.json"), encoding="utf-8") as f:
            p = json.load(f).get("db")
        if p and os.path.exists(p):
            return p
    except (OSError, ValueError, AttributeError):
        pass
    try:
        dbs = [os.path.join(MEMO_DIR, n) for n in os.listdir(MEMO_DIR) if n.lower().endswith(".udb")]
    except OSError:
        dbs = []
    if not dbs:
        return os.path.join(MEMO_DIR, "none.udb")

    def mtime(p):
        return max(os.path.getmtime(q) for q in (p, p + "-wal") if os.path.exists(q))
    return max(dbs, key=mtime)


DB_SRC = _find_db()
DB_NAME = os.path.basename(DB_SRC)
COPY_DIR = os.path.join(tempfile.gettempdir(), "coolmsg-todo")
DAYS = 7  # 최근 며칠치 메시지를 보여줄지

_lock = threading.Lock()
_cache = {"sig": None, "msgs": []}

TODO_WORDS = re.compile(r"까지|제출|부탁|요청|신청|회신|알려\s*주|협조|확인\s*바랍|작성|입력|참석|마감|기한")
QUOTE_SPLIT = re.compile(r"\n?[^\n]*님이 보낸글 >>")
DATE_PATS = [
    re.compile(r"(?:(20\d\d)\s*[.년/-]\s*)?(\d{1,2})\s*[.월/-]\s*(\d{1,2})\s*[.일]?\s*(?:\(\s*[월화수목금토일]\s*\))?"),
]


def _sig():
    sig = []
    for suffix in ("", "-wal"):
        p = DB_SRC + suffix
        if os.path.exists(p):
            st = os.stat(p)
            sig.append((st.st_mtime_ns, st.st_size))
    return tuple(sig)


def _copy_db():
    os.makedirs(COPY_DIR, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        src, dst = DB_SRC + suffix, os.path.join(COPY_DIR, DB_NAME + suffix)
        if os.path.exists(src):
            shutil.copy2(src, dst)
        elif os.path.exists(dst):
            os.remove(dst)
    return os.path.join(COPY_DIR, DB_NAME)


# 임시 폴더의 메시지 파일 복사본: 할 일 창(coolmsg-todo)과 Claude 정리(coolmsg-todo-claude)가 만듦
COPY_DIRS = [COPY_DIR, os.path.join(tempfile.gettempdir(), "coolmsg-todo-claude")]


def _copy_info():
    size, newest = 0, 0.0
    for d in COPY_DIRS:
        for f in (os.listdir(d) if os.path.isdir(d) else []):
            p = os.path.join(d, f)
            if os.path.isfile(p):
                size += os.path.getsize(p)
                newest = max(newest, os.path.getmtime(p))
    return {"bytes": size, "at": datetime.fromtimestamp(newest).isoformat(timespec="minutes") if newest else ""}


def clear_copies():
    """복사본을 지운다. 할 일 창이 켜져 있으면 다음 메시지 확인(30초) 때 다시 만들어진다."""
    with _lock:
        failed = 0
        for d in COPY_DIRS:
            for f in (os.listdir(d) if os.path.isdir(d) else []):
                try:
                    os.remove(os.path.join(d, f))
                except OSError:
                    failed += 1  # 정리 중이라 잠겨 있는 파일
        _cache.update(sig=None)
    return failed


def _parse_msg_date(s):
    m = re.match(r"(\d{4})/(\d{2})/(\d{2}) (\d{2}):(\d{2})", s or "")
    return datetime(*map(int, m.groups())) if m else None


def _find_due(text, sent):
    """'~까지' 근처 날짜를 마감일로 추정. 못 찾으면 None."""
    if not sent:
        return None
    best = None
    for m in re.finditer(r"까지|마감|기한", text):
        window = text[max(0, m.start() - 40): m.start() + 5]
        if re.search(r"오늘", window) and not re.search(r"\d+\s*[.월/]\s*\d+", window):
            best = sent.date()
            break
        if "내일" in window and not re.search(r"\d+\s*[.월/]\s*\d+", window):
            best = sent.date() + timedelta(days=1)
            break
        found = None
        for pat in DATE_PATS:
            for d in pat.finditer(window):
                found = d
        if found:
            y, mo, da = found.groups()
            try:
                mo, da = int(mo), int(da)
                year = int(y) if y else sent.year
                if not y and mo < sent.month - 6:
                    year += 1
                best = date(year, mo, da)
                break
            except ValueError:
                continue
    return best.isoformat() if best else None


def load_messages():
    with _lock:
        sig = _sig()
        if sig and sig == _cache["sig"]:
            return _cache["msgs"]
        path = _copy_db()
        con = sqlite3.connect(path)
        try:
            since = (datetime.now() - timedelta(days=DAYS)).strftime("%Y/%m/%d")
            rows = con.execute(
                "select MessageKey, ReceiveDate, Sender, Title, MessageText, FilePath, IsUnRead "
                "from tbl_recv where ReceiveDate >= ? and (DeletedDate is null or DeletedDate = '') "
                "order by MessageKey desc", (since,)).fetchall()
        finally:
            con.close()
        msgs = []
        for key, d, sender, title, text, fp, unread in rows:
            text = (text or "").replace("\r\n", "\n").strip()
            own = QUOTE_SPLIT.split(text, maxsplit=1)[0].strip()  # 인용된 이전 대화 제외
            own = re.sub(r"\n{3,}", "\n\n", own)
            sent = _parse_msg_date(d)
            files = re.findall(r"\|([^|]+\.[A-Za-z0-9]{2,5})\|\d+\|", fp or "")
            is_reply = "님이 보낸글 >>" in text
            candidate = bool(TODO_WORDS.search(own)) and not (is_reply and len(own) < 40)
            msgs.append({
                "key": key,
                "date": sent.isoformat(timespec="minutes") if sent else d,
                "sender": re.sub(r"\([A-Za-z0-9_.@-]+\)$", "", sender or ""),
                "title": (title or "").strip(),
                "text": own[:1500],
                "files": files,
                "unread": bool(unread),
                "reply": is_reply,
                "candidate": candidate,
                "due": _find_due(own, sent) if candidate else None,
            })
        _cache.update(sig=sig, msgs=msgs)
        return msgs


def load_one(key):
    """메시지 한 건의 원문 전체 (인용된 이전 대화 포함)."""
    load_messages()  # 복사본 최신화
    with _lock:
        if not os.path.exists(os.path.join(COPY_DIR, DB_NAME)):
            _copy_db()
        con = sqlite3.connect(os.path.join(COPY_DIR, DB_NAME))
        try:
            r = con.execute(
                "select MessageKey, ReceiveDate, Sender, Title, MessageText, FilePath, ReferenceList "
                "from tbl_recv where MessageKey = ?", (key,)).fetchone()
        finally:
            con.close()
    if not r:
        return None
    k, d, sender, title, text, fp, refs = r
    sent = _parse_msg_date(d)
    return {
        "key": k,
        "date": sent.isoformat(timespec="minutes") if sent else d,
        "sender": re.sub(r"\([A-Za-z0-9_.@-]+\)$", "", sender or ""),
        "title": (title or "").strip(),
        "text": re.sub(r"\n{3,}", "\n\n", (text or "").replace("\r\n", "\n").strip()),
        "files": re.findall(r"\|([^|]+\.[A-Za-z0-9]{2,5})\|\d+\|", fp or ""),
        "saved": [bool(_file_path(f)) for f in re.findall(r"\|([^|]+\.[A-Za-z0-9]{2,5})\|\d+\|", fp or "")],
        "receivers": int(m.group(1)) if (m := re.match(r"\|(\d+)\|", refs or "")) else 0,
    }


# ── 첨부 파일 열기: 쿨메신저가 저장한 '받은 파일' 폴더에 있는 것만, 문서·그림만 ──
OPEN_EXT = {".hwp", ".hwpx", ".pdf", ".xlsx", ".xls", ".csv", ".docx", ".doc", ".pptx", ".ppt",
            ".txt", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".zip"}


def _files_dir():
    try:
        with open(os.path.join(APP_DIR, "config.json"), encoding="utf-8") as f:
            d = json.load(f).get("files")
        if d and os.path.isdir(d):
            return d
    except (OSError, ValueError):
        pass
    return os.path.join(os.path.expanduser("~"), "Documents", "CoolMessenger Files", "Received Files")


def _file_path(name):
    base = os.path.realpath(_files_dir())
    p = os.path.realpath(os.path.join(base, name))
    if os.path.dirname(p) != base or os.path.splitext(p)[1].lower() not in OPEN_EXT:
        return None
    return p if os.path.isfile(p) else None


def open_file(p):
    """탐색기에서 더블클릭한 것처럼 연다. 이 서버가 직접 실행하면 한PDF가 창 없이 멈추는 일이 있었음."""
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe")
    subprocess.Popen(f'"{exe}" "{p}"')  # 파일 이름에 쉼표가 있어도 되게 항상 따옴표로 감쌈


# ── 설정: settings.json {"auto": 자동 정리 켬/끔} + 내업무.txt (AI에게 알려 줄 내 업무) ──
PROFILE_TEMPLATE = ("학교급·교과: (예: 중학교 과학)\n맡은 업무: (예: 학적 업무, 방과후)\n"
                    "담임: (예: 2학년 3반 / 담임 아님)\n해당 없는 일: (예: 자율동아리 담당 아님)\n")


CODEX_TASK = "CoolMessengerTodoCodex"
_NOWIN = 0x08000000  # CREATE_NO_WINDOW


def _codex_status():
    """Codex 쪽 준비 상태: 프로그램 설치 여부, 작업 스케줄러 등록 여부."""
    import subprocess
    found = any(shutil.which(n) for n in ("codex.cmd", "codex.exe", "codex")) or \
        os.path.exists(os.path.join(os.environ.get("APPDATA", ""), "npm", "codex.cmd"))
    try:
        r = subprocess.run(["schtasks", "/Query", "/TN", CODEX_TASK], capture_output=True, creationflags=_NOWIN, timeout=10)
        task = r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        task = False
    return found, task


def _codex_task(enable):
    import subprocess
    try:
        r = subprocess.run(["schtasks", "/Change", "/TN", CODEX_TASK, "/ENABLE" if enable else "/DISABLE"],
                           capture_output=True, creationflags=_NOWIN, timeout=10)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _claude_ready():
    return os.path.exists(os.path.join(os.path.expanduser("~"), ".claude", "scheduled-tasks", "coolmsg-todo-update", "SKILL.md"))


def _engine(s):
    e = s.get("engine")
    return e if e in ("claude", "codex") else ("codex" if _codex_status()[1] and not _claude_ready() else "claude")


def _get_settings():
    s = _read_json("settings.json", {})
    try:
        with open(os.path.join(APP_DIR, "내업무.txt"), encoding="utf-8-sig") as f:
            profile = f.read()
    except OSError:
        profile = ""
    t = _read_json("tasks.json", {})
    codex_found, codex_task = _codex_status()
    return {"ok": True, "auto": s.get("auto", True) is not False, "profile": profile or PROFILE_TEMPLATE,
            "by": t.get("by", ""), "updated": t.get("updated", ""), "engine": _engine(s), "copy": _copy_info(),
            "ready": {"claude": _claude_ready(), "codex": codex_found and codex_task}}


def _set_settings(req):
    s = _read_json("settings.json", {})
    if "auto" in req:
        s["auto"] = bool(req["auto"])
    if req.get("engine") in ("claude", "codex"):
        s["engine"] = req["engine"]
    if "auto" in req or "engine" in req:
        _write_json("settings.json", s)
        # Codex 작업은 'Codex를 쓰고 자동 정리 켬'일 때만 켜 둔다 (Claude는 settings.json을 보고 스스로 건너뜀)
        if _codex_status()[1]:
            _codex_task(_engine(s) == "codex" and s.get("auto", True) is not False)
    if "profile" in req:
        text = str(req["profile"]).replace("\r\n", "\n")[:4000]
        p = os.path.join(APP_DIR, "내업무.txt")
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(p + ".tmp", p)


def _read_json(name, default):
    p = os.path.join(APP_DIR, name)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _write_json(name, data):
    p = os.path.join(APP_DIR, name)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _local_origin_ok(self):
        origin = self.headers.get("Origin")
        return origin in (None, f"http://{HOST}:{PORT}", f"http://localhost:{PORT}")

    def do_GET(self):
        path = self.path.split("?")[0]
        try:
            if path in ("/", "/index.html"):
                with open(os.path.join(APP_DIR, "할일.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if path == "/api/messages":
                return self._send(200, {"ok": True, "messages": load_messages(),
                                        "checked": datetime.now().isoformat(timespec="seconds")})
            if path == "/api/message":
                m = re.search(r"key=(\d+)", self.path)
                msg = load_one(int(m.group(1))) if m else None
                return self._send(200 if msg else 404, {"ok": bool(msg), "message": msg})
            if path == "/api/tasks":
                return self._send(200, _read_json("tasks.json", {"tasks": []}))
            if path == "/api/state":
                return self._send(200, _read_json("state.json", {}))
            if path == "/api/settings":
                return self._send(200, _get_settings())
            return self._send(404, {"ok": False})
        except Exception as e:  # DB 잠김 등
            return self._send(500, {"ok": False, "error": str(e)})

    def do_POST(self):
        if self.path == "/api/open" and self._local_origin_ok():
            # 메시지에 달린 첨부 이름일 때만, 받은 파일 폴더 안의 파일을 기본 프로그램으로 연다
            try:
                n = int(self.headers.get("Content-Length", 0))
                req = json.loads(self.rfile.read(min(n, 10_000)).decode("utf-8"))
                msg = load_one(int(req["key"]))
                name = str(req["name"])
                p = _file_path(name) if msg and name in msg["files"] else None
                if not p:
                    return self._send(404, {"ok": False})
                open_file(p)
                return self._send(200, {"ok": True})
            except (ValueError, KeyError, TypeError, OSError):
                return self._send(400, {"ok": False})
        if self.path == "/api/clear-copy" and self._local_origin_ok():
            failed = clear_copies()
            return self._send(200, {"ok": failed == 0, "failed": failed, "copy": _copy_info()})
        if self.path == "/api/codex-setup" and self._local_origin_ok():
            # ⚙ 설정에서 'ChatGPT'를 눌렀는데 아직 연결 전이면, 이 폴더의 Codex 켜기 파일을 새 창으로 연다
            bat = os.path.join(APP_DIR, "자동정리_Codex_켜기.bat")
            try:
                os.startfile(bat)
                return self._send(200, {"ok": True})
            except OSError:
                return self._send(500, {"ok": False})
        if self.path == "/api/settings" and self._local_origin_ok():
            try:
                n = int(self.headers.get("Content-Length", 0))
                _set_settings(json.loads(self.rfile.read(min(n, 50_000)).decode("utf-8")))
                return self._send(200, _get_settings())
            except (ValueError, TypeError, OSError):
                return self._send(400, {"ok": False})
        if self.path != "/api/state" or not self._local_origin_ok():
            return self._send(403, {"ok": False})
        n = int(self.headers.get("Content-Length", 0))
        if n > 2_000_000:
            return self._send(413, {"ok": False})
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8"))
            _write_json("state.json", data)
            return self._send(200, {"ok": True})
        except ValueError:
            return self._send(400, {"ok": False})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer.allow_reuse_address = False  # Windows에서 같은 포트에 두 번 뜨는 것 방지
    try:
        srv = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        sys.exit(0)  # 이미 실행 중
    srv.serve_forever()
