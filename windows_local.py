"""本地控制台只监听本机，启动前不接入任何真实账号。"""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

BASE=Path(__file__).resolve().parent
os.chdir(BASE)
DATA=BASE/'data'
URL='http://127.0.0.1:17880'
MODES={'preview':'仅预演','send':'发送网盘消息','ship':'发送并申请平台发货'}
STOP=threading.Event()
READY=threading.Event()

def environment():
    DATA.mkdir(exist_ok=True)
    password=DATA/'first-login.txt'
    if not password.exists():
        with password.open('x',encoding='ascii') as f:
            f.write(secrets.token_hex(14)+'Zx5')
    return dict(os.environ,API_HOST='127.0.0.1',API_PORT='17880',ADMIN_PASSWORD=password.read_text().strip(),
                FISH_PREPARED='1',SQL_LOG_ENABLED='false',DB_PATH=str(DATA/'xianyu_data.db'),
                PYTHONUNBUFFERED='1',PYTHONUTF8='1',USER_REGISTRATION_ENABLED='false')

def set_mode(value):
    if value not in MODES:
        raise ValueError(value)
    tmp=DATA/'mode.tmp'
    tmp.write_text(value,encoding='ascii')
    tmp.replace(DATA/'mode.txt')

def health():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(URL+'/health',timeout=2) as r:
            return json.load(r).get('status')=='healthy'
    except Exception:
        return False

def heartbeat(event):
    # 每小时一个文件，保留最近 25 个小时的后台探测结果。
    now=time.time()
    path=DATA/time.strftime("health-%Y%m%d%H.log",time.localtime(now))
    try:
        new_hour=not path.exists()
        with path.open("a",encoding="ascii") as f:
            print(int(now),event,file=f)
        if new_hour:
            for old in DATA.glob("health-"+"[0-9]"*10+".log"):
                if old.stat().st_mtime < now-25*3600:
                    old.unlink()
    except OSError:
        pass  # 记录失败不能中断守护进程

def supervise(env):
    failures=0
    while not STOP.is_set():
        start=time.monotonic()
        missed=0
        heartbeat("start")
        with (DATA/'server.log').open('ab') as out:
            proc=subprocess.Popen([sys.executable,'-X','utf8','Start.py'],env=env,stdout=out,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
            try:
                while proc.poll() is None and not STOP.wait(2 if not READY.is_set() else 25):
                    ok=health()
                    heartbeat("ok" if ok else "failed")
                    if ok:
                        missed=0
                        READY.set()
                    elif READY.is_set() or time.monotonic()-start>120:
                        missed+=1
                        if READY.is_set() and missed<3:
                            continue
                        print('健康检查未通过，将重新启动。可在 data/server.log 查看详情。')
                        break
            finally:
                heartbeat("stop" if STOP.is_set() else "interrupted")
                READY.clear()
                if proc.poll() is None:
                    proc.terminate()
                    try:proc.wait(10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
        if STOP.is_set():break
        failures=failures+1 if time.monotonic()-start<180 else 0
        if failures>=3:
            print('连续启动失败，已停止。请查看 data/server.log，再重新打开 Start.cmd。')
            STOP.set()
            break
        STOP.wait(10)

def main():
    with socket.socket() as check:
        try:check.bind(('127.0.0.1',17880))
        except OSError:raise SystemExit('17880 端口已占用，请检查是否重复启动。')
    env=environment()
    os.environ['DB_PATH']=env['DB_PATH']
    from app.drive_local import mode,recent
    if mode() not in MODES or not (DATA/'mode.txt').exists():set_mode('preview')
    if os.name=='nt':
        import msvcrt
        lock=(DATA/'launcher.lock').open('a+b')
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    worker=threading.Thread(target=supervise,args=(env,),daemon=True)
    worker.start()
    print('正在启动网盘交付助手，当前模式为 '+MODES.get(mode(),'预演'))
    try:
        for _ in range(90):
            if READY.wait(1) or STOP.is_set():break
        if READY.is_set():webbrowser.open(URL)
        print('管理地址 '+URL+'  管理员 admin，首次密码可按 6 查看。')
        print('请保持此窗口打开。按 0 停止服务后再关闭窗口。')
        while not STOP.is_set():
            print('\n'+('服务正常' if READY.is_set() else '等待服务启动')+' ｜ '+MODES.get(mode(),'预演'))
            print('1 管理页面   2 仅预演   3 只发消息   4 消息并发货')
            print('5 查看交付与补货记录   6 查看初始密码   0 停止')
            action=input('请选择 > ').strip()
            if action=='0':break
            if action=='1' and READY.is_set():webbrowser.open(URL)
            if action=='2':set_mode('preview')
            if action in ('3','4'):
                target='send' if action=='3' else 'ship'
                print('该模式会真实'+MODES[target]+'，下次重启仍生效。')
                if input('输入 LIVE 确认 > ').strip()=='LIVE':set_mode(target)
            if action=='5':
                print('最近的预演与异常')
                file=DATA/'checks.log'
                if file.exists():
                    for line in file.read_text(encoding='utf8').splitlines()[-15:]:print(line)
                print('时间  账号  订单  商品  结果')
                for row in recent():print('  '.join(row))
            if action=='6':print('首次密码（修改密码后失效） '+env['ADMIN_PASSWORD'])
    except (KeyboardInterrupt,EOFError):
        pass
    finally:
        STOP.set()
        worker.join(15)

if __name__=='__main__':
    main()
