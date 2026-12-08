"""Non-blocking audio warnings. Always runs on a background thread (paper Sec. 3.2.8)."""
import platform
import shutil
import subprocess
import sys
import threading


def _beep(level: str) -> None:
    count = 3 if level == "CRITICAL" else 1
    system = platform.system()
    try:
        if system == "Windows":
            import winsound  # type: ignore

            for _ in range(count):
                winsound.Beep(1800 if level == "CRITICAL" else 1000, 350)
            return
        if system == "Darwin" and shutil.which("afplay"):
            for _ in range(count):
                subprocess.run(["afplay", "/System/Library/Sounds/Funk.aiff"], check=False)
            return
        for tool, arg in (("paplay", "/usr/share/sounds/freedesktop/stereo/bell.oga"),
                          ("aplay", "/usr/share/sounds/alsa/Front_Center.wav")):
            if shutil.which(tool):
                for _ in range(count):
                    subprocess.run([tool, arg], check=False, stderr=subprocess.DEVNULL)
                return
    except Exception:
        pass
    sys.stdout.write("\a" * count)
    sys.stdout.flush()


def play_async(level: str) -> threading.Thread:
    thread = threading.Thread(target=_beep, args=(level,), daemon=True, name="ddm-audio")
    thread.start()
    return thread
