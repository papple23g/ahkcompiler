"""由目前的原始碼產生離線版。

兩個工具頁直接用本專案樣板渲染（不讀取正式網站），連同相依檔整組寫入
protable/ 並打包 ZIP。如果替換失敗且無法自動還原，會保留舊資料夾供復原。

用法（repository 根目錄）：python onlineToOffline.py
"""
import argparse
import hashlib
import os
import re
import shutil
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path

from django.core.files import locks

from myapp.release import OFFLINE_VERSION, OFFLINE_ZIP

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / 'offline' / 'vendor'
VENDOR_SUMS = ROOT / 'offline' / 'vendor.sha256'
MEDIA = ROOT / 'static' / 'blockly' / 'media'
TOOLS = ('ahktool', 'ahkblockly')
# 固定時間戳讓相同原始碼產生相同的 ZIP。
ZIP_TIMESTAMP = (2026, 12, 3, 0, 0, 0)

REMOTE_ELEMENT = re.compile(
    r'<(?:script|link|iframe|img|source|audio|video)\b[^<>]*?\s(?:src|href)\s*=\s*["\']?(?:https?:|wss?:|//)',
    re.IGNORECASE,
)
LOCAL_REFERENCE = re.compile(r'(?:src|href)="(lib/[^"]+)"')
ONLINE_ONLY = (
    'googletagmanager.com', 'google-analytics.com', 'pagead2.googlesyndication.com',
    'adsbygoogle', 'ca-pub-', 'data-ad-', 'google-adsense-account', 'ahk_ads',
    'connect.facebook.net', 'disqus_thread', 'comments.js', 'hackmd.io/',
    'compile.papple23g.com', 'cdn.rawgit.com', 'use.fontawesome.com', 'w3schools.com/w3css',
)

README = f"""AHK 語法產生器 離線版 {OFFLINE_VERSION}

1. 解壓縮整個資料夾（lib 資料夾需與兩個 HTML 放在一起）。
2. 用瀏覽器開啟 ahkblockly.html（積木）或 ahktool.html（填表）。
3. 產生的語法採用 AutoHotkey v1.1，請以 AutoHotkey v1.1 執行。

不需要網路即可產生與複製語法、匯入與另存積木檔。
留言、使用說明與常見問題請至 https://papple23g-ahkcompiler.herokuapp.com/
授權：本專案採 MIT（LICENSE）；第三方元件授權見 LICENSES 與 lib/blockly/media/LICENSE。
"""


def text_bytes(path: Path) -> bytes:
    """文字檔一律以 LF 輸出，避免 checkout 的換行設定影響成品。"""
    return path.read_bytes().replace(b'\r\n', b'\n')


def verified_vendor_files() -> dict[str, bytes]:
    expected = {}
    for line in VENDOR_SUMS.read_text(encoding='utf-8').splitlines():
        digest, name = line.split('  ', 1)
        expected[name] = digest
    present = {path.relative_to(VENDOR).as_posix() for path in VENDOR.rglob('*') if path.is_file()}
    if present != set(expected):
        raise ValueError(f'offline/vendor 與 vendor.sha256 清單不一致：{sorted(present ^ set(expected))}')
    files = {}
    for name, digest in expected.items():
        data = (VENDOR / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'offline/vendor/{name} 的 SHA-256 不符')
        files[name] = data
    return files


def render_page(tool: str) -> str:
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ahkcompiler.settings')
    import django
    django.setup()
    from django.template.loader import render_to_string

    from myapp.views import page_context
    return render_to_string('ahk_webpage.html', page_context(tool, offline=True))


def check_page(tool: str, html: str, names: set[str]) -> None:
    remote = REMOTE_ELEMENT.search(html)
    if remote:
        raise ValueError(f'{tool}.html 仍載入遠端資源：{remote.group(0)[:120]}')
    leftovers = [token for token in ONLINE_ONLY if token in html]
    if leftovers:
        raise ValueError(f'{tool}.html 仍含線上功能：{leftovers}')
    missing = sorted(set(LOCAL_REFERENCE.findall(html)) - names)
    if missing:
        raise ValueError(f'{tool}.html 引用了未打包的檔案：{missing}')


def collect_files() -> dict[str, bytes]:
    """回傳離線版的完整檔案內容；全部通過檢查才回傳。"""
    files = verified_vendor_files()
    files['lib/workspace.js'] = text_bytes(ROOT / 'static' / 'workspace.js')
    files['lib/favicon200218-2.ico'] = (ROOT / 'static' / 'favicon200218-2.ico').read_bytes()
    for path in sorted(MEDIA.iterdir()):
        name = f'lib/blockly/media/{path.name}'
        files[name] = text_bytes(path) if path.name == 'LICENSE' else path.read_bytes()
    files['LICENSE'] = text_bytes(ROOT / 'LICENSE')
    files['README.txt'] = ('﻿' + README).replace('\n', '\r\n').encode('utf-8')
    for tool in TOOLS:
        html = render_page(tool).replace('\r\n', '\n')
        check_page(tool, html, set(files))
        files[f'{tool}.html'] = html.encode('utf-8')
    return files


def write_zip(path: Path, files: dict[str, bytes]) -> None:
    with zipfile.ZipFile(path, 'w') as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, files[name], compresslevel=9)


def publish(output: Path, zip_path: Path) -> None:
    output = output.resolve()
    zip_path = zip_path.resolve()
    if zip_path.is_relative_to(output) or output.is_relative_to(zip_path):
        raise ValueError('ZIP 和離線目錄必須使用彼此獨立的路徑')
    lock_dir = Path(tempfile.gettempdir()) / 'ahkcompiler-export-locks'
    lock_dir.mkdir(mode=0o700, exist_ok=True)
    with ExitStack() as resources:
        for path in (output, zip_path):
            key = hashlib.sha256(os.fsencode(os.path.normcase(path))).hexdigest()
            handle = resources.enter_context((lock_dir / key).open('a+b'))
            if not locks.lock(handle, locks.LOCK_EX | locks.LOCK_NB):
                raise RuntimeError(f'無法取得離線匯出鎖定：{path}')
            resources.callback(locks.unlock, handle)
        install_release(output, zip_path)


def install_release(output: Path, zip_path: Path) -> None:
    files = collect_files()
    output.parent.mkdir(parents=True, exist_ok=True)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='.offline-', dir=output.parent))
    staged_zip = zip_path.with_name(f'.{zip_path.name}.{work.name}')
    stage = work / 'new'
    previous = work / 'previous'
    installed = False
    try:
        for name, data in files.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        write_zip(staged_zip, files)
        if output.exists():
            os.rename(output, previous)
        try:
            os.rename(stage, output)
            os.replace(staged_zip, zip_path)
            installed = True
        except BaseException:
            try:
                if output.exists() and not stage.exists():
                    os.rename(output, stage)
                if previous.exists():
                    os.rename(previous, output)
            except OSError as error:
                error.add_note(f'離線目錄無法還原，請檢查：{work}')
                raise
            raise
    finally:
        staged_zip.unlink(missing_ok=True)
        # 舊檔若無法移回原位，保留暫存資料夾供人工復原。
        if installed or not previous.exists():
            shutil.rmtree(work, ignore_errors=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description='產生 AHK 語法產生器離線版')
    parser.add_argument('--output', type=Path, default=ROOT / 'protable')
    parser.add_argument('--zip', type=Path, default=ROOT / 'dist' / OFFLINE_ZIP)
    arguments = parser.parse_args(argv)
    publish(arguments.output.resolve(), arguments.zip.resolve())
    digest = hashlib.sha256(arguments.zip.read_bytes()).hexdigest()
    print(f'{arguments.zip.resolve()}\nSHA-256 {digest}')


if __name__ == '__main__':
    main()
