"""쿨메신저 할 일 — 테두리 없는 창 (pywebview + Windows WebView2).
서버(server.py)를 같이 켜고, 창 위치·크기를 기억합니다."""
import json
import os
import subprocess
import sys
import time
import urllib.request

_LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sticky.log")


def _early_log(msg):
    try:
        with open(_LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


_early_log(f"프로그램 실행됨 {sys.argv[1:]}")  # 켜질 때 문제 추적용

try:
    import webview
except ImportError:
    import traceback
    _early_log(traceback.format_exc())
    import ctypes
    ctypes.windll.user32.MessageBoxW(
        None, "화면 부품(pywebview)이 설치되어 있지 않습니다.\n앱 폴더의 '설치.bat'을 더블클릭해서 설치해 주세요.",
        "쿨메신저 할 일", 0x30)
    sys.exit(1)

APP_DIR = os.path.dirname(os.path.abspath(__file__))
URL = "http://127.0.0.1:48291/"
POS_FILE = os.path.join(APP_DIR, "window.json")
DEFAULT = {"x": None, "y": 60, "w": 380, "h": 760, "top": False}


def server_alive():
    try:
        urllib.request.urlopen(URL + "api/tasks", timeout=1)
        return True
    except Exception:
        return False


def ensure_server():
    if server_alive():
        return
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    subprocess.Popen([pyw, os.path.join(APP_DIR, "server.py")], cwd=APP_DIR,
                     creationflags=0x08000000)  # CREATE_NO_WINDOW
    for _ in range(150):  # 켜질 때 느릴 수 있어 최대 30초 기다림
        if server_alive():
            return
        time.sleep(0.2)
    log("서버가 30초 안에 켜지지 않음")


def load_pos():
    try:
        with open(POS_FILE, encoding="utf-8") as f:
            return {**DEFAULT, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULT)


class Api:
    """JS에서 부르는 함수들. 창 객체는 _win(밑줄)으로 숨겨서 JS 쪽에 노출하지 않음."""

    def __init__(self, pos):
        self._win = None
        self._pos = pos

    def get_on_top(self):
        return bool(self._pos.get("top"))

    def toggle_on_top(self):
        self._pos["top"] = not self._pos.get("top")
        set_topmost(self._pos["top"])  # pywebview의 on_top은 다른 스레드에서 바꾸면 창이 멈춤
        self._save()
        return self._pos["top"]

    def get_bounds(self):
        p = self._pos
        return {"x": p["x"], "y": p["y"], "w": p["w"], "h": p["h"]}

    def set_bounds(self, x, y, w, h):
        """가장자리 손잡이로 크기 조절할 때 JS가 부름."""
        w, h = max(300, int(w)), max(300, int(h))
        from webview.window import FixPoint
        x = int(x)
        if x != self._pos["x"]:  # 왼쪽 가장자리: 오른쪽 끝을 고정하고 넓히기
            self._win.resize(w, h, fix_point=FixPoint.NORTH | FixPoint.EAST)
            self._pos.update(x=self._pos["x"] + self._pos["w"] - w)
        else:
            self._win.resize(w, h)
        self._pos.update(w=w, h=h)

    def end_resize(self):
        self._save()

    def minimize(self):
        self._win.minimize()

    def close(self):
        self._win.destroy()

    # 이벤트로 받은 값만 기록 (창 속성을 직접 읽지 않음 → 멈춤 방지)
    def _moved(self, x, y):
        self._pos.update(x=x, y=y)
        self._save()

    def _resized(self, w, h):
        self._pos.update(w=w, h=h)
        self._save()

    def _save(self):
        try:
            with open(POS_FILE, "w", encoding="utf-8") as f:
                json.dump(self._pos, f)
        except OSError:
            pass


def already_running():
    """이미 창이 떠 있으면 그 창을 앞으로 가져오고 True."""
    import ctypes
    global _MUTEX
    if globals().get("_MUTEX"):  # 같은 프로세스에서 재시도할 때
        return False
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    _MUTEX = k32.CreateMutexW(None, False, "coolmsg-todo-sticky")
    if k32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return False
    hwnd = u32.FindWindowW(None, "쿨메신저 할 일")
    if hwnd:
        u32.ShowWindow(hwnd, 9)  # SW_RESTORE
        u32.SetForegroundWindow(hwnd)
    return True


ICON = os.path.join(APP_DIR, "icon.ico")


def find_hwnd(wait=5.0):
    import ctypes
    u32 = ctypes.windll.user32
    end = time.time() + wait
    while True:
        hwnd = u32.FindWindowW(None, "쿨메신저 할 일")
        if hwnd or time.time() > end:
            return hwnd
        time.sleep(0.1)


def set_topmost(on):
    """Win32로 직접 '항상 위' 설정. SWP_ASYNCWINDOWPOS라 창 스레드를 기다리지 않음."""
    import ctypes
    hwnd = find_hwnd(1.0)
    if not hwnd:
        return
    HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
    flags = 0x0001 | 0x0002 | 0x0010 | 0x4000  # NOSIZE | NOMOVE | NOACTIVATE | ASYNCWINDOWPOS
    ctypes.windll.user32.SetWindowPos(ctypes.c_void_p(hwnd), ctypes.c_void_p(HWND_TOPMOST if on else HWND_NOTOPMOST),
                                      0, 0, 0, 0, flags)


def set_window_icon(*_):
    """창·작업표시줄 아이콘을 icon.ico로. PostMessage라서 창을 멈추게 하지 않음."""
    import ctypes
    u32 = ctypes.windll.user32
    u32.LoadImageW.restype = ctypes.c_void_p
    hwnd = find_hwnd()
    if not hwnd or not os.path.exists(ICON):
        return
    for kind, size in ((1, 48), (0, 16)):  # ICON_BIG, ICON_SMALL
        h = u32.LoadImageW(None, ICON, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
        if h:
            u32.PostMessageW(hwnd, 0x80, kind, ctypes.c_void_p(h))  # WM_SETICON


LOG = os.path.join(APP_DIR, "sticky.log")


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except OSError:
        pass


def main():
    if already_running():
        return
    if "--startup" in sys.argv:  # 컴퓨터 켤 때: 윈도우가 다 뜰 때까지 잠깐 기다림
        time.sleep(20)
    try:  # 작업표시줄에서 파이썬이 아니라 별도 앱으로 묶이게
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CoolMessenger.Todo")
    except Exception:
        pass
    ensure_server()
    pos = load_pos()
    x = pos.get("x")
    if x is None:  # 처음엔 화면 오른쪽
        try:
            x = webview.screens[0].width - pos["w"] - 24
        except Exception:
            x = 1100
        pos["x"] = x
    api = Api(pos)
    win = webview.create_window(
        "쿨메신저 할 일", URL, js_api=api, x=x, y=pos["y"], width=pos["w"], height=pos["h"],
        frameless=True, easy_drag=False, on_top=bool(pos.get("top")), resizable=True,
        background_color="#F8F5EE", min_size=(300, 300))
    api._win = win
    win.events.moved += api._moved
    win.events.resized += api._resized
    import threading
    win.events.shown += lambda: threading.Thread(target=set_window_icon, daemon=True).start()
    webview.start(gui="edgechromium", private_mode=False,
                  storage_path=os.path.join(APP_DIR, ".webview"))


if __name__ == "__main__":
    import traceback
    for attempt in range(3):  # 켜질 때 실패하면 잠시 뒤 다시 시도
        try:
            log(f"시작 (시도 {attempt + 1}, {' '.join(sys.argv[1:])})")
            main()
            break
        except Exception:
            log(traceback.format_exc())
            time.sleep(15)
