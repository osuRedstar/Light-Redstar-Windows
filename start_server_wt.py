"""
Windows Terminal 한 창에 서버들(켤 서버 목록 15~23)을 '탭'으로 한 번에 띄우는 스크립트.

- wt.exe 공식 커맨드라인(new-tab) 사용 (ShellExecuteW 로 앱 실행 별칭 호출)
- -w 0 : 이미 열린 Windows Terminal 창이 있으면 거기에 탭 추가, 없으면 새 창
- 각 탭은 powershell -NoExit 로 실행 → 서버가 죽어도 탭이 닫히지 않음
- CONIN$ 에 명령을 직접 입력해 ↑ 방향키로 이전 명령을 다시 불러올 수 있음

사용법:
    py start_server_wt.py            # 실행
    py start_server_wt.py --dry-run  # 실제 실행 없이 명령만 출력

주의: 명령 안에 ';' 를 쓰면 wt가 탭 구분자로 인식하므로 쓰지 마세요.
"""
import ctypes
import ctypes.wintypes as wt
import glob
import os
import subprocess
import sys

SCRIPT_PATH = os.path.abspath(__file__)

# (탭 이름, 작업 폴더, PowerShell 명령)  ← 순서대로 탭이 열림. 필요 없는 건 주석 처리
# wireguard 는 docker-compose 의 restart 규칙으로 상시 켜져 있으므로 제외
SERVERS = [
    ("filebrowser",      r"B:\filebrowser",                             r".\filebrowser.bat"),
    ("RealistikAPI",     r"B:\redstar\new.redstar.moe\RealistikAPI",    r".\RealistikAPI.exe"),
    ("hanayo",           r"B:\redstar\new.redstar.moe\hanayo-akatsuki", r".\hanayo.exe"),
    ("초보의 봇",         r"B:\초보의 봇 2\Discord-Bot-main",             "node index.js"),
    ("discord.aodd.moe", r"B:\초보의 봇 2\discord.aodd.moe",            "py main.py"),
    ("mistserver",       r"C:\Program Files\MistServer\bin",            r".\MistController.exe"),
    ("iperf3",           r"C:\iperf-3.19",                              r".\iperf3.exe -s"),
    ("gomail",           r"C:\Users\Administrator\Downloads\smtp_go",   r".\mailserver.exe"),
    ("mvno",             r"A:\mvnopricetracker",                        r".\mvno-tracker.exe"),
]


class _KEY_EVENT_RECORD(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("UnicodeChar", wt.WCHAR), ("AsciiChar", ctypes.c_char)]
    _fields_ = [
        ("bKeyDown", wt.BOOL),
        ("wRepeatCount", wt.WORD),
        ("wVirtualKeyCode", wt.WORD),
        ("wVirtualScanCode", wt.WORD),
        ("uChar", _U),
        ("dwControlKeyState", wt.DWORD),
    ]


class _INPUT_RECORD(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("KeyEvent", _KEY_EVENT_RECORD), ("_pad", ctypes.c_byte * 16)]
    _fields_ = [("EventType", wt.WORD), ("Event", _U)]


def feed_console(lines):
    """현재 콘솔 입력 버퍼(CONIN$)에 키 입력을 넣어 쉘이 직접 타이핑받은 것처럼 실행 + ↑ 히스토리 저장"""
    kernel32 = ctypes.windll.kernel32
    GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
    FILE_SHARE_READ, FILE_SHARE_WRITE = 0x1, 0x2
    OPEN_EXISTING = 3
    h = kernel32.CreateFileW(
        "CONIN$", GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None,
    )
    if h in (0, -1, wt.HANDLE(-1).value):
        return

    records = []
    for line in lines:
        for ch in line + "\r":
            vk = 0x0D if ch == "\r" else 0
            for down in (True, False):
                rec = _INPUT_RECORD(EventType=1)  # KEY_EVENT
                rec.Event.KeyEvent = _KEY_EVENT_RECORD(
                    bKeyDown=down, wRepeatCount=1, wVirtualKeyCode=vk,
                    wVirtualScanCode=0, dwControlKeyState=0,
                )
                rec.Event.KeyEvent.uChar.UnicodeChar = ch
                records.append(rec)

    arr = (_INPUT_RECORD * len(records))(*records)
    written = wt.DWORD()
    kernel32.WriteConsoleInputW(h, arr, len(records), ctypes.byref(written))
    kernel32.CloseHandle(h)


def build_tab(title, workdir, command):
    return (
        f'new-tab --title "{title}" --suppressApplicationTitle -d "{workdir}" '
        f"powershell.exe -NoExit -Command \"py '{SCRIPT_PATH}' --feed '{command}'\""
    )


def find_wt():
    # wt.exe 는 0바이트 'App 실행 별칭'이라 Python 3.6 Popen/ShellExecute 에서 실패할 수 있음
    # → 실제 WindowsTerminal.exe 경로를 찾아 직접 실행
    matches = sorted(glob.glob(r"C:\Program Files\WindowsApps\Microsoft.WindowsTerminal_*\WindowsTerminal.exe"))
    return matches[-1] if matches else "wt.exe"


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--feed":
        feed_console([sys.argv[2]])
        return

    wt_exe = find_wt()
    args = "-w 0 " + " ; ".join(build_tab(*s) for s in SERVERS)

    if "--dry-run" in sys.argv:
        print(f'"{wt_exe}" {args}')
        return

    subprocess.Popen(f'"{wt_exe}" {args}')


if __name__ == "__main__":
    main()
