"""启动冒烟：离屏运行真实入口 main.py 若干秒，验证不抛异常。"""
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = dict(os.environ)
env["QT_QPA_PLATFORM"] = "offscreen"
env["PYTHONUNBUFFERED"] = "1"

proc = subprocess.Popen(
    [sys.executable, os.path.join(ROOT, "main.py"), "--minimized"],
    cwd=ROOT,
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
time.sleep(8)
alive = proc.poll() is None
proc.terminate()
try:
    out, _ = proc.communicate(timeout=6)
except subprocess.TimeoutExpired:
    proc.kill()
    out, _ = proc.communicate()

print("=== 应用输出 ===")
print(out[-4000:] if out else "(无输出)")
print("=== 进程在 8 秒后仍存活:", alive, "===")
sys.exit(0 if alive else 1)
