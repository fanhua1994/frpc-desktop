"""应用自动更新：检测 GitHub Releases 新版本、下载并替换重启"""
import hashlib
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import requests

from .version import RELEASE_NAME_PREFIX, __version__, load_release_info

UPDATE_REPO = "fanhua1994/frpc-desktop"
GITHUB_LATEST_API = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
GITHUB_RELEASES_ATOM = f"https://github.com/{UPDATE_REPO}/releases.atom"
RELEASES_PAGE = f"https://github.com/{UPDATE_REPO}/releases"

GITHUB_HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "frpc-desktop",
}

MAX_UPDATE_BYTES = 300 * 1024 * 1024
MIN_UPDATE_BYTES = 1024 * 1024
_CHUNK_SIZE = 64 * 1024
_VERSION_PATTERN = re.compile(r"^[vV]?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?$")


class _DownloadCancelled(Exception):
    """内部使用：下载被取消"""


# ---------------------------------------------------------------------------
# 版本号处理
# ---------------------------------------------------------------------------
def parse_version(version):
    """解析版本号，返回 (数字段元组, 预发布标识) 或 None"""
    match = _VERSION_PATTERN.match(str(version or "").strip())
    if not match:
        return None
    numbers = tuple(int(part) for part in match.group(1).split("."))
    while len(numbers) < 4:
        numbers += (0,)
    return numbers, match.group(2)


def _version_sort_key(version):
    parsed = parse_version(version)
    if parsed is None:
        return None
    numbers, prerelease = parsed
    if prerelease:
        pre_key = tuple(
            (0, int(part)) if part.isdigit() else (1, part)
            for part in prerelease.split(".")
        )
        return numbers, 0, pre_key
    return numbers, 1, ()


def is_newer_version(latest, current):
    """判断 latest 是否比 current 更新"""
    latest_key = _version_sort_key(latest)
    current_key = _version_sort_key(current)
    if latest_key is None or current_key is None:
        return False
    return latest_key > current_key


def get_current_version():
    """返回当前运行版本号（打包后以 release_info.json 为准）"""
    version = str(load_release_info().get("version") or __version__).strip()
    return version.lstrip("vV") or __version__


# ---------------------------------------------------------------------------
# GitHub Releases 检测
# ---------------------------------------------------------------------------
def _select_windows_asset(assets, version):
    """从发布资源中挑选 Windows 安装包"""
    exe_assets = []
    for item in assets or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "")
        url = item.get("browser_download_url") or item.get("url") or ""
        if not name.lower().endswith(".exe") or not url:
            continue
        exe_assets.append(
            {
                "name": name,
                "url": url,
                "size": int(item.get("size") or 0),
                "digest": str(item.get("digest") or ""),
                "updated_at": item.get("updated_at") or "",
            }
        )
    if not exe_assets:
        return None
    expected = f"{RELEASE_NAME_PREFIX}-{version}.exe".lower()
    for asset in exe_assets:
        if asset["name"].lower() == expected:
            return asset
    for asset in exe_assets:
        if RELEASE_NAME_PREFIX.lower() in asset["name"].lower():
            return asset
    return exe_assets[0]


def _parse_release(item):
    if not isinstance(item, dict):
        return None
    if item.get("draft") or item.get("prerelease"):
        return None
    tag = str(item.get("tag_name") or "").strip()
    version = tag[1:] if tag[:1] in ("v", "V") else tag
    if not parse_version(version):
        return None
    tag = tag or f"v{version}"
    html_url = item.get("html_url") or f"{RELEASES_PAGE}/tag/{tag}"
    return {
        "version": version,
        "tag": tag,
        "name": item.get("name") or tag,
        "notes": item.get("body") or "",
        "html_url": html_url,
        "published_at": item.get("published_at") or "",
        "asset": _select_windows_asset(item.get("assets") or [], version),
    }


def _fetch_latest_from_atom(timeout=15):
    """GitHub API 不可用时，从 releases.atom 兜底获取最新版本号"""
    try:
        response = requests.get(
            GITHUB_RELEASES_ATOM,
            headers={"User-Agent": "frpc-desktop"},
            timeout=timeout,
        )
        if response.status_code != 200:
            return None, f"获取版本信息失败（HTTP {response.status_code}）"
        root = ET.fromstring(response.content)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns):
            title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
            link = ""
            link_el = entry.find("atom:link", ns)
            if link_el is not None:
                link = link_el.get("href") or ""
            tag = ""
            match = re.search(r"/releases/tag/([^/]+)$", link)
            if match:
                tag = match.group(1)
            elif re.match(r"^[vV]?\d+\.\d+", title):
                tag = title.split()[0]
            if not tag:
                continue
            version = tag[1:] if tag[:1] in ("v", "V") else tag
            if not parse_version(version):
                continue
            filename = f"{RELEASE_NAME_PREFIX}-{version}.exe"
            asset = {
                "name": filename,
                "url": f"{RELEASES_PAGE}/download/{tag}/{filename}",
                "size": 0,
                "digest": "",
                "updated_at": "",
            }
            return {
                "version": version,
                "tag": tag,
                "name": title or tag,
                "notes": "",
                "html_url": f"{RELEASES_PAGE}/tag/{tag}",
                "published_at": entry.findtext(
                    "atom:updated", default="", namespaces=ns
                )
                or "",
                "asset": asset,
            }, None
        return None, "未找到可用的发布版本"
    except requests.exceptions.RequestException:
        return None, "无法连接 GitHub"
    except Exception as exc:
        return None, f"解析版本信息失败：{exc}"


def fetch_latest_release(timeout=15):
    """
    获取 GitHub 最新正式版本信息。

    返回:
        (release, error)
        release: {
            version, tag, name, notes, html_url, published_at,
            asset: {name, url, size, digest}
        } 或 None
    """
    api_error = None
    try:
        response = requests.get(GITHUB_LATEST_API, headers=GITHUB_HEADERS, timeout=timeout)
        if response.status_code == 200:
            release = _parse_release(response.json())
            if release:
                return release, None
            api_error = "发布信息格式异常"
        elif response.status_code == 404:
            api_error = "仓库尚未发布可用版本"
        elif response.status_code == 403:
            api_error = "GitHub API 请求受限（HTTP 403）"
        else:
            api_error = f"获取版本信息失败（HTTP {response.status_code}）"
    except requests.exceptions.RequestException:
        api_error = "无法连接 GitHub"
    except Exception as exc:
        api_error = f"解析版本信息失败：{exc}"

    release, _atom_error = _fetch_latest_from_atom(timeout)
    if release:
        return release, None
    return None, api_error or "获取版本信息失败"


# ---------------------------------------------------------------------------
# 下载更新
# ---------------------------------------------------------------------------
def get_update_dir():
    """更新包缓存目录（用户级，不依赖程序所在目录是否可写）"""
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "frpc-desktop", "updates")
    os.makedirs(path, exist_ok=True)
    return path


def get_update_file_path(version):
    """获取指定版本更新包的本地缓存路径"""
    safe = re.sub(r"[^0-9A-Za-z._-]", "_", str(version or "").strip()) or "unknown"
    return os.path.join(get_update_dir(), f"{RELEASE_NAME_PREFIX}-{safe}.exe")


def _sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_update_file(path, asset=None):
    """校验下载的更新包，返回 (ok, error)"""
    if not path or not os.path.exists(path):
        return False, "更新文件不存在"
    try:
        size = os.path.getsize(path)
    except OSError as exc:
        return False, f"无法读取更新文件：{exc}"
    if size < MIN_UPDATE_BYTES:
        return False, "更新文件过小，可能下载不完整"
    expected_size = int((asset or {}).get("size") or 0)
    if expected_size and size != expected_size:
        return False, "更新文件大小与发布信息不一致"
    digest = str((asset or {}).get("digest") or "")
    if digest.lower().startswith("sha256:"):
        expected_hash = digest.split(":", 1)[1].strip().lower()
        try:
            actual_hash = _sha256_file(path)
        except OSError as exc:
            return False, f"无法读取更新文件：{exc}"
        if expected_hash and actual_hash != expected_hash:
            return False, "更新文件校验失败（SHA256 不一致）"
    try:
        with open(path, "rb") as handle:
            magic = handle.read(2)
    except OSError as exc:
        return False, f"无法读取更新文件：{exc}"
    if magic != b"MZ":
        return False, "更新文件不是有效的 Windows 可执行程序"
    return True, None


def is_update_ready(release):
    """本地是否已缓存且校验通过该版本的更新包"""
    if not release:
        return False
    path = get_update_file_path(release.get("version"))
    ok, _ = _verify_update_file(path, release.get("asset"))
    return ok


def _iter_download_urls(direct_url):
    yield direct_url
    yield f"https://ghproxy.net/{direct_url}"
    yield f"https://mirror.ghproxy.com/{direct_url}"


def _download_once(url, tmp_path, progress_callback=None, cancel_event=None):
    headers = {"User-Agent": "frpc-desktop", "Accept": "application/octet-stream"}
    with requests.get(
        url,
        headers=headers,
        stream=True,
        timeout=(10, 60),
        allow_redirects=True,
    ) as response:
        if response.status_code != 200:
            raise RuntimeError(f"HTTP {response.status_code}")
        total = int(response.headers.get("content-length") or 0)
        if total > MAX_UPDATE_BYTES:
            raise RuntimeError("安装包超过大小限制")
        downloaded = 0
        with open(tmp_path, "wb") as handle:
            for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
                if cancel_event is not None and cancel_event.is_set():
                    raise _DownloadCancelled()
                if not chunk:
                    continue
                downloaded += len(chunk)
                if downloaded > MAX_UPDATE_BYTES:
                    raise RuntimeError("安装包超过大小限制")
                handle.write(chunk)
                if progress_callback:
                    progress_callback(downloaded, total)


def download_update(release, progress_callback=None, cancel_event=None):
    """
    下载指定版本的更新包并校验。

    返回:
        (path, error)
    """
    if not release or not release.get("version"):
        return None, "缺少版本信息"
    asset = release.get("asset") or {}
    url = asset.get("url")
    if not url:
        return None, "该版本未提供 Windows 安装包"

    dest_path = get_update_file_path(release["version"])
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    tmp_path = dest_path + ".part"
    last_error = None
    for attempt_url in _iter_download_urls(url):
        try:
            _download_once(attempt_url, tmp_path, progress_callback, cancel_event)
        except _DownloadCancelled:
            _safe_remove(tmp_path)
            return None, "已取消下载"
        except Exception as exc:
            last_error = exc
            _safe_remove(tmp_path)
            continue
        ok, verify_error = _verify_update_file(tmp_path, asset)
        if ok:
            try:
                os.replace(tmp_path, dest_path)
            except OSError as exc:
                _safe_remove(tmp_path)
                return None, f"保存更新文件失败：{exc}"
            return dest_path, None
        # 文件已完整下载但校验不通过，不再尝试镜像，直接报错
        _safe_remove(tmp_path)
        return None, f"下载的更新包无效：{verify_error}"
    return None, f"下载失败：{last_error}"


def _safe_remove(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# 应用更新（Windows 打包环境）
# ---------------------------------------------------------------------------
def can_self_update():
    """当前是否为可通过批处理脚本自我替换的打包环境"""
    return os.name == "nt" and bool(getattr(sys, "frozen", False))


def _build_update_script():
    """生成更新替换批处理脚本（纯 ASCII，路径通过环境变量传入）"""
    return "\r\n".join(
        [
            "@echo off",
            "setlocal",
            "set /a WAIT_COUNT=0",
            ":wait",
            "if %WAIT_COUNT% GEQ 60 goto replace",
            '%SystemRoot%\\System32\\tasklist.exe /FI "PID eq %FRPC_UPDATE_PID%" 2>nul | %SystemRoot%\\System32\\find.exe "%FRPC_UPDATE_PID%" >nul',
            "if errorlevel 1 goto replace",
            "set /a WAIT_COUNT+=1",
            "%SystemRoot%\\System32\\ping.exe -n 2 127.0.0.1 >nul",
            "goto wait",
            ":replace",
            "set /a MOVE_TRY=0",
            ":move_retry",
            'move /Y "%FRPC_UPDATE_SOURCE%" "%FRPC_UPDATE_TARGET%" >nul 2>nul',
            "if not errorlevel 1 goto launch",
            "set /a MOVE_TRY+=1",
            "if %MOVE_TRY% GEQ 10 goto launch",
            "%SystemRoot%\\System32\\ping.exe -n 2 127.0.0.1 >nul",
            "goto move_retry",
            ":launch",
            'cd /d "%FRPC_UPDATE_CWD%"',
            'start "" "%FRPC_UPDATE_TARGET%"',
            '(goto) 2>nul & del "%~f0"',
            "",
        ]
    )


def apply_update_and_restart(downloaded_path):
    """
    生成并启动替换脚本：等待当前进程退出 -> 覆盖 exe -> 重新启动。

    返回:
        (ok, error)
    """
    if not can_self_update():
        return False, "当前为开发运行模式，不支持自动替换程序，请运行打包后的 exe"
    if not downloaded_path or not os.path.exists(downloaded_path):
        return False, "更新文件不存在，请重新下载"

    target = os.path.abspath(sys.executable)
    if not target.lower().endswith(".exe"):
        return False, "当前程序不是可执行文件"
    if os.path.normcase(os.path.abspath(downloaded_path)) == os.path.normcase(target):
        return False, "更新文件与当前程序相同"

    script_path = os.path.join(get_update_dir(), "apply_update.bat")
    script = _build_update_script()
    try:
        with open(script_path, "w", encoding="ascii", newline="") as handle:
            handle.write(script)
    except OSError as exc:
        return False, f"写入更新脚本失败：{exc}"

    env = os.environ.copy()
    env.update(
        {
            "FRPC_UPDATE_PID": str(os.getpid()),
            "FRPC_UPDATE_SOURCE": os.path.abspath(downloaded_path),
            "FRPC_UPDATE_TARGET": target,
            "FRPC_UPDATE_CWD": os.getcwd(),
        }
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.Popen(
            ["cmd.exe", "/c", script_path],
            cwd=get_update_dir(),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
            close_fds=True,
        )
    except Exception as exc:
        return False, f"启动更新脚本失败：{exc}"
    return True, None
