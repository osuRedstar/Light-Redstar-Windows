"""
ConEmu 한 창에 서버들을 '탭'으로 한 번에 띄우는 스크립트.

실행 순서
  0) XAMPP (MySQL 3306 / Apache 81 / FileZilla 21)  → 포트가 열릴 때까지 대기
  1) '켤 서버 목록들.txt' 순서대로 탭 생성
     - nginx(80), redis(6379) 가 켜질 때까지 기다린 뒤 나머지 서버를 띄움

- ConEmu 가 꺼져 있으면 새 창을 만들고, 켜져 있으면 그 창에 탭으로 추가(-Single)
- 각 탭은 "cd /d 폴더" 로 이동한 뒤 명령 실행, 실행한 명령도 화면에 출력
- 포트를 아는 서비스(nginx, redis)는 이미 켜져 있으면 건너뜀
- 서버가 죽어도 탭이 닫히지 않음 (cmd /k)

사용법:
    py start_server_tabs.py            # 실행
    py start_server_tabs.py --dry-run  # 실제 실행 없이 명령만 출력
"""
import ctypes
import ctypes.wintypes as wt
import os
import socket
import subprocess
import sys
import time

SCRIPT_PATH = os.path.abspath(__file__)

CONEMU = r"C:\Program Files\ConEmu\ConEmu64.exe"
XAMPP_CONTROL = r"C:\xampp\xampp-control.exe"
WAIT_TIMEOUT = 60  # 초

# XAMPP 모듈: (이름, 포트)  - xampp-control 의 Autostart 설정으로 켜짐
XAMPP_PORTS = [
    ("MySQL",     3306),
    ("Apache",    81),
    ("FileZilla", 21),
]

# '켤 서버 목록들.txt' 순서.  탭 이름 = '환경변수로 서버 시작' 폴더의 bat 이름
#   (탭 이름, 폴더, 실행 명령(없으면 cd 만), 포트(이미 켜져 있으면 건너뜀), 여기까지 켜질 때까지 대기)
# ※ 폴더 경로에 공백이 있으면 안 됨
SERVERS = [
    ("discord.redstar.moe", r"B:\redstar\discord.redstar.moe", "py main.py"),
    ("nginx",               r"C:\nginx",                       "nginx.exe",     80),
    ("redis",               r"B:\redstar\Redis",               "redis.bat",     6379, True),
    ("RealistikPanel",      r"B:\redstar\RealistikPanel",      "py main.py"),
    ("cheesegull",          r"B:\redstar\cheesegull",          "cheesegull.bat"),
    ("lets.py",             r"B:\redstar\lets",                "py lets.py"),
    ("pep.py",              r"B:\redstar\pep.py",              "py pep.py"),
    ("avatarserver.py",     r"B:\redstar\avatar-server",       "py avatarserver.py"),
    ("API",                 r"B:\redstar\api",                 "wsl ./API"),
    ("Frontend",            r"B:\redstar\Frontend",            "wsl ./frontend"),
    ("mediaserver",         r"B:\redstar\mediaserver",         "py main.py"),
    ("lazer",               r"B:\redstar\lazer",               ""),
]

DRY_RUN = "--dry-run" in sys.argv


def port_open(port, host="127.0.0.1"):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def wait_ports(items):
    """items: [(이름, 포트)]  전부 열릴 때까지 대기. 계속 진행하면 True"""
    if DRY_RUN or not items:
        return True
    deadline = time.time() + WAIT_TIMEOUT
    pending = list(items)
    while pending and time.time() < deadline:
        for name, port in list(pending):
            if port_open(port):
                print(f"  [OK] {name} ({port})")
                pending.remove((name, port))
        if pending:
            time.sleep(1)

    if not pending:
        return True
    names = ", ".join(f"{n}({p})" for n, p in pending)
    print(f"  [!] {WAIT_TIMEOUT}초 안에 안 켜짐: {names}")
    return input("  그래도 계속할까요? (y/N) ").strip().lower() == "y"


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
    """현재 콘솔 입력 버퍼(CONIN$)에 키 입력을 넣어 cmd 가 직접 타이핑받은 것처럼 실행 + ↑ 히스토리 저장"""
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


def build_task(title, workdir, command):
    # CmdInit.cmd 로 초록 프롬프트 설정 + CONIN$ 에 직접 입력해 ↑ 방향키 히스토리까지 남김
    feed = f'py "{SCRIPT_PATH}" --feed "{workdir}"'
    if command:
        feed += f' "{command}"'
    return (
        f'cmd.exe /s /k "call "%ConEmuBaseDir%\\CmdInit.cmd" && {feed}" '
        f'-new_console:t:"{title}"'
    )


def open_tabs(tabs):
    """tabs: [(이름, 폴더, 명령)]  ConEmu 에 탭으로 띄움 (꺼져 있으면 새 창)"""
    if not tabs:
        return
    tasks = " ||| ".join(build_task(*t) for t in tabs)
    cmdline = f'"{CONEMU}" -Single -runlist {tasks}'
    if DRY_RUN:
        print("  " + cmdline)
        return
    subprocess.Popen(cmdline)
    time.sleep(2)  # 다음 묶음이 같은 창에 붙도록 창이 뜰 시간 확보


def process_running(exe_name):
    out = subprocess.run(
        ["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/NH"],
        stdout=subprocess.PIPE, universal_newlines=True,
    ).stdout
    return exe_name.lower() in out.lower()


def step_xampp():
    print("[XAMPP] MySQL / Apache / FileZilla")
    pending = [(n, p) for n, p in XAMPP_PORTS if not port_open(p)]
    if not pending:
        print("  이미 전부 켜져 있음")
        return True
    if DRY_RUN:
        print(f"  xampp-control.exe 실행 후 대기: {pending}")
        return True

    if process_running("xampp-control.exe"):
        print("  XAMPP 컨트롤 패널은 떠 있지만 모듈이 꺼져 있음 → 패널에서 Start 눌러주세요")
    else:
        print("  xampp-control.exe 실행 (Autostart 설정된 모듈이 자동 시작됨)")
        os.startfile(XAMPP_CONTROL)
    return wait_ports(pending)


def step_servers():
    print("[서버]")
    batch, ports = [], []
    for entry in SERVERS:
        title, workdir, command = entry[:3]
        port = entry[3] if len(entry) > 3 else None
        barrier = entry[4] if len(entry) > 4 else False

        if port and port_open(port):
            print(f"  이미 켜져 있음: {title} ({port})")
        else:
            print(f"  탭: {title}")
            batch.append((title, workdir, command))
            if port:
                ports.append((title, port))

        if barrier:
            open_tabs(batch)
            if not wait_ports(ports):
                return
            batch, ports = [], []

    open_tabs(batch)


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "--feed":
        workdir = sys.argv[2]
        command = sys.argv[3] if len(sys.argv) >= 4 else ""
        lines = [f"cd /d {workdir}"]
        if command:
            lines.append(command)
        feed_console(lines)
        return

    if not step_xampp():
        return
    step_servers()
    print("완료")


if __name__ == "__main__":
    main()
