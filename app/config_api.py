import json
import os
import re
from datetime import date, datetime, time
from typing import Any, Dict, List, Optional, Tuple

import requests

from .util import FRPC_CONFIG_JSON, FRPC_TOML_DISPLAY, FRPC_TOML_FILE, LOG_FILE_TOML

try:
    import tomllib
except ImportError:
    import tomli as tomllib

# 管理方式：local = 本机启动 frpc；remote = 连接内网其他设备的 frpc 管理面板
MANAGE_MODE_LOCAL = "local"
MANAGE_MODE_REMOTE = "remote"

# 远程管理默认端口（与 frpc webServer 默认端口一致）
DEFAULT_REMOTE_PORT = 7400


# ---------------------------------------------------------------------------
# 基础配置读取
# ---------------------------------------------------------------------------
def _load_app_config() -> Dict[str, Any]:
    """读取 frpc_config.json，失败时返回空字典"""
    if not os.path.exists(FRPC_CONFIG_JSON):
        return {}
    try:
        with open(FRPC_CONFIG_JSON, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def get_manage_mode() -> str:
    """获取当前管理方式：local 或 remote"""
    mode = str(_load_app_config().get('manage_mode') or MANAGE_MODE_LOCAL).strip().lower()
    return MANAGE_MODE_REMOTE if mode == MANAGE_MODE_REMOTE else MANAGE_MODE_LOCAL


def is_remote_mode() -> bool:
    """当前是否为局域网远程管理模式"""
    return get_manage_mode() == MANAGE_MODE_REMOTE


def get_remote_settings() -> Dict[str, Any]:
    """获取远程管理目标配置（host / port / user / password）"""
    config = _load_app_config()
    try:
        port = int(config.get('remote_port') or DEFAULT_REMOTE_PORT)
    except (TypeError, ValueError):
        port = DEFAULT_REMOTE_PORT
    return {
        'host': str(config.get('remote_host') or '').strip(),
        'port': port,
        'user': str(config.get('remote_user') or ''),
        'password': str(config.get('remote_password') or ''),
    }


def get_remote_target_display() -> str:
    """远程管理目标的显示文本，例如 192.168.1.10:7400"""
    settings = get_remote_settings()
    host = settings['host']
    if not host:
        return '未配置远程目标'
    return f"{host}:{settings['port']}"


def _remote_auth(settings: Optional[Dict[str, Any]] = None) -> Optional[Tuple[str, str]]:
    """远程管理认证信息；用户名与密码均为空时返回 None"""
    settings = settings or get_remote_settings()
    user = settings.get('user') or ''
    password = settings.get('password') or ''
    if user and password:
        return (user, password)
    return None


def get_web_auth() -> Optional[Tuple[str, str]]:
    """获取当前管理目标的 Web 服务认证信息"""
    if is_remote_mode():
        return _remote_auth()

    config = _load_app_config()
    username = config.get('web_username', '')
    password = config.get('web_password', '')
    if username and password:
        return (username, password)
    return None


def get_base_url() -> Optional[str]:
    """获取当前管理目标的管理接口 baseUrl"""
    if is_remote_mode():
        settings = get_remote_settings()
        if not settings['host']:
            return None
        return f"http://{settings['host']}:{settings['port']}"

    config = _load_app_config()
    web_addr = config.get('web_addr')
    web_port = config.get('web_port')
    if not web_addr or not web_port:
        return None
    return f"http://{web_addr}:{web_port}"


def _base_url_error() -> str:
    """baseUrl 缺失时的提示文案"""
    if is_remote_mode():
        return "未配置远程管理目标，请在「设置 → 连接方式」中填写目标 IP 与端口"
    return f"无法获取 baseUrl，请检查 {FRPC_TOML_DISPLAY} 配置"


def _connection_error_text() -> str:
    """连接失败时的提示文案（按管理方式区分）"""
    if is_remote_mode():
        return "连接失败，请确认远程实例可达（IP、端口、防火墙及目标 frpc 的 webServer 配置）"
    return "连接失败，请确保 frpc 服务正在运行"


# ---------------------------------------------------------------------------
# HTTP 请求辅助
# ---------------------------------------------------------------------------
def _http_request(method: str, url: str, **kwargs) -> requests.Response:
    """
    发送管理接口请求。

    管理接口始终位于本机或内网，禁用系统环境变量中的 HTTP(S)_PROXY，
    避免请求被转发到代理导致内网地址无法访问。
    """
    session = requests.Session()
    session.trust_env = False
    try:
        return session.request(method, url, **kwargs)
    finally:
        session.close()


def test_remote_connection(
    host: str,
    port: Any,
    username: str = "",
    password: str = "",
    timeout: float = 3.0,
) -> Dict[str, Any]:
    """
    测试远程 frpc 管理面板连通性（GET /api/status）

    返回:
        {"ok": bool, "message": str, "status_code": int | None}
    """
    host = (host or "").strip()
    if not host:
        return {"ok": False, "message": "请输入目标地址", "status_code": None}
    try:
        port_int = int(port)
    except (TypeError, ValueError):
        return {"ok": False, "message": "端口格式不正确", "status_code": None}
    if port_int < 1 or port_int > 65535:
        return {"ok": False, "message": "端口必须在 1-65535 之间", "status_code": None}

    url = f"http://{host}:{port_int}/api/status"
    auth = (username, password) if username and password else None
    try:
        response = _http_request("GET", url, auth=auth, timeout=timeout)
    except requests.exceptions.ConnectionError:
        return {
            "ok": False,
            "status_code": None,
            "message": "无法连接到目标主机，请确认 IP、端口、防火墙，以及目标 frpc 是否开启了 webServer",
        }
    except requests.exceptions.Timeout:
        return {
            "ok": False,
            "status_code": None,
            "message": f"连接超时：{host}:{port_int} 无响应",
        }
    except requests.exceptions.InvalidURL:
        return {"ok": False, "status_code": None, "message": "目标地址格式不正确"}
    except Exception as e:
        return {"ok": False, "status_code": None, "message": f"连接异常：{str(e)}"}

    if response.status_code == 200:
        return {"ok": True, "status_code": 200, "message": "连接成功，已通过 frpc 管理接口认证"}
    if response.status_code == 401:
        if auth is None:
            message = "认证失败（401）：该实例已启用访问认证，请填写用户名与密码"
        else:
            message = "认证失败（401）：用户名或密码错误"
        return {"ok": False, "status_code": 401, "message": message}
    return {
        "ok": False,
        "status_code": response.status_code,
        "message": f"目标返回异常状态码：{response.status_code}",
    }


# ---------------------------------------------------------------------------
# 配置读取 / 写入接口
# ---------------------------------------------------------------------------
def read_config_file() -> Optional[Dict[str, Any]]:
    """
    读取配置文件
    接口：GET http://baseUrl/api/config
    frpc 返回 text/plain 的 TOML 内容；兼容 JSON 响应
    """
    base_url = get_base_url()
    if not base_url:
        return {"error": _base_url_error()}

    try:
        url = f"{base_url}/api/config"
        auth = get_web_auth()
        response = _http_request("GET", url, auth=auth, timeout=5)

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                return {"content": response.text}
        return _response_error(response, "请求失败")
    except requests.exceptions.ConnectionError:
        return {"error": _connection_error_text()}
    except requests.exceptions.Timeout:
        return {"error": "请求超时"}
    except Exception as e:
        return {"error": f"请求异常: {str(e)}"}


def fetch_config_content(timeout: float = 5) -> Tuple[Optional[str], Optional[str]]:
    """
    获取当前目标 frpc 的完整 TOML 配置文本

    返回:
        (content, error)：成功时 error 为 None；失败时 content 为 None
    """
    base_url = get_base_url()
    if not base_url:
        return None, _base_url_error()

    try:
        response = _http_request(
            "GET",
            f"{base_url}/api/config",
            auth=get_web_auth(),
            timeout=timeout,
        )
    except requests.exceptions.ConnectionError:
        return None, _connection_error_text()
    except requests.exceptions.Timeout:
        return None, "请求超时"
    except Exception as e:
        return None, f"请求异常: {str(e)}"

    if response.status_code == 200:
        return response.text, None
    return None, _response_error_text(response)


def _response_error_text(response: requests.Response) -> str:
    """把非成功响应转换为可读的错误信息"""
    if response.status_code == 401:
        if get_web_auth() is None:
            return "认证失败（401）：目标实例已启用访问认证，请配置用户名与密码"
        return "认证失败（401）：用户名或密码错误"
    error_message = f"请求失败，状态码: {response.status_code}"
    try:
        error_json = response.json()
        if isinstance(error_json, dict):
            for key in ("error", "message", "msg"):
                if error_json.get(key):
                    return str(error_json[key])
    except Exception:
        pass
    if response.text:
        error_message = f"{error_message}: {response.text[:200]}"
    return error_message


def _response_error(response: requests.Response, prefix: str = "请求失败") -> Dict[str, Any]:
    return {
        "error": f"{prefix}，状态码: {response.status_code}",
        "status_code": response.status_code,
        "response": response.text,
    }


def reload_config() -> Optional[Dict[str, Any]]:
    """
    重载配置文件
    接口：GET http://baseUrl/api/reload
    使配置生效
    """
    base_url = get_base_url()
    if not base_url:
        return {"error": _base_url_error()}

    try:
        url = f"{base_url}/api/reload"
        auth = get_web_auth()
        response = _http_request("GET", url, auth=auth, timeout=5)

        if response.status_code in [200, 201, 204]:
            # 尝试解析 JSON 响应，如果没有响应体则返回成功
            try:
                return response.json()
            except Exception:
                return {"success": True, "status_code": response.status_code, "message": "配置重载成功"}

        # 尝试解析错误响应（可能是 JSON 格式）
        error_message = _response_error_text(response)
        return {
            "error": error_message,
            "status_code": response.status_code,
            "response": response.text,
        }
    except requests.exceptions.ConnectionError:
        return {"error": _connection_error_text()}
    except requests.exceptions.Timeout:
        return {"error": "请求超时"}
    except Exception as e:
        return {"error": f"请求异常: {str(e)}"}


def write_config_file(config_data: str, auto_reload: bool = True) -> Optional[Dict[str, Any]]:
    """
    写入配置文件
    接口：PUT http://baseUrl/api/config

    参数:
        config_data: TOML 格式的配置字符串
        auto_reload: 是否在写入后自动重载配置（默认 True）
    """
    if not config_data:
        return {"error": "配置内容为空，无法写入"}

    base_url = get_base_url()
    if not base_url:
        return {"error": _base_url_error()}

    try:
        url = f"{base_url}/api/config"
        # 发送 TOML 格式的字符串，Content-Type 为 text/plain
        headers = {'Content-Type': 'text/plain; charset=utf-8'}
        auth = get_web_auth()
        response = _http_request(
            "PUT",
            url,
            data=config_data.encode('utf-8'),
            headers=headers,
            auth=auth,
            timeout=5,
        )

        if response.status_code in [200, 201, 204]:
            result = {
                "success": True,
                "status_code": response.status_code,
                "message": "配置写入成功"
            }

            # 尝试解析 JSON 响应
            try:
                json_response = response.json()
                result.update(json_response)
            except Exception:
                pass

            # 如果启用自动重载，则调用重载接口
            if auto_reload:
                reload_result = reload_config()
                if "error" in reload_result:
                    result["reload_error"] = reload_result["error"]
                    result["reload_status_code"] = reload_result.get("status_code")
                    result["reload_response"] = reload_result.get("response", "")
                    result["message"] = f"配置写入成功，但重载失败: {reload_result['error']}"
                else:
                    result["reload_success"] = True
                    result["message"] = "配置写入并重载成功"

            return result
        return _response_error(response)
    except requests.exceptions.ConnectionError:
        return {"error": _connection_error_text()}
    except requests.exceptions.Timeout:
        return {"error": "请求超时"}
    except Exception as e:
        return {"error": f"请求异常: {str(e)}"}


def query_config(key: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """
    查询配置文件
    如果提供 key，则查询特定配置项；否则返回全部配置
    接口：GET http://baseUrl/api/config?key=xxx
    """
    base_url = get_base_url()
    if not base_url:
        return {"error": _base_url_error()}

    try:
        url = f"{base_url}/api/config"
        params = {}
        if key:
            params['key'] = key

        auth = get_web_auth()
        response = _http_request("GET", url, params=params, auth=auth, timeout=5)
        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                return {"content": response.text}
        return _response_error(response)
    except requests.exceptions.ConnectionError:
        return {"error": _connection_error_text()}
    except requests.exceptions.Timeout:
        return {"error": "请求超时"}
    except Exception as e:
        return {"error": f"请求异常: {str(e)}"}


def get_proxy_status() -> Optional[Dict[str, Any]]:
    """
    查询代理列表和状态
    接口：GET http://baseUrl/api/status

    返回格式示例:
    {
        "tcp": [
            {
                "name": "test-tcp",
                "type": "tcp",
                "status": "start error",
                "err": "proxy [test-tcp] already exists",
                "local_addr": "192.168.0.107:6969",
                "plugin": "",
                "remote_addr": ""
            }
        ]
    }
    """
    base_url = get_base_url()
    if not base_url:
        return {"error": _base_url_error()}

    try:
        url = f"{base_url}/api/status"
        auth = get_web_auth()
        response = _http_request("GET", url, auth=auth, timeout=5)

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError:
                return {}
        if response.status_code == 401:
            return {"error": _response_error_text(response), "status_code": 401}
        return _response_error(response)
    except requests.exceptions.ConnectionError:
        return {"error": _connection_error_text()}
    except requests.exceptions.Timeout:
        return {"error": "请求超时"}
    except Exception as e:
        return {"error": f"请求异常: {str(e)}"}


def read_frpc_toml_content() -> Optional[str]:
    """
    读取当前目标的配置内容：
    - 本机模式：直接读取本地 frpc.toml
    - 远程模式：通过管理接口获取远程 frpc 的配置
    """
    if is_remote_mode():
        content, _error = fetch_config_content()
        return content

    if not os.path.exists(FRPC_TOML_FILE):
        return None

    try:
        with open(FRPC_TOML_FILE, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception:
        return None


def check_frpc_service_status() -> Optional[int]:
    """
    通过 API 检测 frpc 服务是否在运行

    返回:
        status_code: HTTP 状态码，如果连接成功返回 200，连接失败返回 None
    """
    try:
        base_url = get_base_url()
        if not base_url:
            return None

        # 尝试连接 status API，使用较短的超时时间避免阻塞
        url = f"{base_url}/api/status"
        auth = get_web_auth()
        timeout = 1.0 if is_remote_mode() else 0.5
        response = _http_request("GET", url, auth=auth, timeout=timeout)
        return response.status_code
    except Exception:
        return None


# ---------------------------------------------------------------------------
# TOML 序列化（远程配置写回时保留未知字段）
# ---------------------------------------------------------------------------
_BARE_KEY_RE = re.compile(r'^[A-Za-z0-9_-]+$')


def _format_toml_key(key: Any) -> str:
    key = str(key)
    if _BARE_KEY_RE.match(key):
        return key
    return json.dumps(key, ensure_ascii=False)


def _format_toml_value(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_format_toml_value(item) for item in value) + "]"
    if isinstance(value, dict):
        items = [
            f"{_format_toml_key(k)} = {_format_toml_value(v)}"
            for k, v in value.items()
            if v is not None
        ]
        return "{ " + ", ".join(items) + " }" if items else "{}"
    raise TypeError(f"不支持的 TOML 值类型: {type(value).__name__}")


def _is_table_array(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(item, dict) for item in value)


def serialize_toml(data: Dict[str, Any]) -> str:
    """
    将字典序列化为 TOML 文本。

    - 嵌套字典输出为点号键（auth.method = "token"）
    - 字典数组输出为 [[table]]（如 [[proxies]]）
    - 空字典/None 字段跳过，空字典数组省略
    """
    lines: List[str] = []

    def emit_entries(table: Dict[str, Any], prefix: str = "", top_level: bool = False):
        for key, value in table.items():
            if value is None:
                continue
            full_key = f"{prefix}.{_format_toml_key(key)}" if prefix else _format_toml_key(key)
            if isinstance(value, dict):
                if not value:
                    continue
                emit_entries(value, full_key, top_level=False)
            elif _is_table_array(value) and top_level:
                # 顶层数组表留到第二遍输出
                continue
            else:
                lines.append(f"{full_key} = {_format_toml_value(value)}")

    emit_entries(data, top_level=True)

    for key, value in data.items():
        if isinstance(value, dict) or not _is_table_array(value):
            continue
        for item in value:
            lines.append("")
            lines.append(f"[[{_format_toml_key(key)}]]")
            emit_entries(item, top_level=False)

    return "\n".join(lines).rstrip() + "\n"


def update_remote_config_with_proxies(
    proxies: List[Dict[str, Any]],
    auto_reload: bool = True,
) -> Dict[str, Any]:
    """
    更新远程 frpc 的代理配置。

    先读取远程完整配置，仅替换 proxies 字段后写回，从而保留远程实例的
    serverAddr、webServer 认证、transport 等其余配置项。
    """
    content, error = fetch_config_content()
    if error or content is None:
        return {"error": error or "无法读取远程配置"}

    try:
        data = tomllib.loads(content)
    except Exception as e:
        return {"error": f"远程配置解析失败：{str(e)}"}
    if not isinstance(data, dict):
        return {"error": "远程配置格式不正确"}

    if proxies:
        data["proxies"] = [dict(proxy) for proxy in proxies]
    else:
        data.pop("proxies", None)
    try:
        new_content = serialize_toml(data)
    except Exception as e:
        return {"error": f"远程配置生成失败：{str(e)}"}

    return write_config_file(new_content, auto_reload=auto_reload)


def generate_toml_config(
    server_addr: str,
    server_port: int,
    auth_token: Optional[str] = None,
    web_addr: str = "127.0.0.1",
    web_port: int = 7400,
    log_level: str = "info",
    proxies: Optional[list] = None
) -> str:
    """
    生成 TOML 格式的配置字符串

    参数:
        server_addr: 服务器地址
        server_port: 服务器端口
        auth_token: 认证 token（可选）
        web_addr: Web 服务地址
        web_port: Web 服务端口
        log_level: 日志级别，可选值为 trace, debug, info, warn, error，默认 info
        proxies: 代理配置列表，每个代理为字典格式
            示例: [{"name": "test-tcp", "type": "tcp", "localIP": "192.168.0.107",
                   "localPort": 6969, "remotePort": 7503}]

    返回:
        TOML 格式的配置字符串
    """
    config_lines = [
        f'serverAddr = "{server_addr}"',
        f'serverPort = {server_port}',
        '',
        '# 认证配置',
        'auth.method = "token"'
    ]

    if auth_token:
        config_lines.append(f'auth.token = "{auth_token}"')
    else:
        config_lines.append('# auth.token = ""')

    config_lines.extend([
        '',
        '# 监控',
        f'webServer.addr = "{web_addr}"',
        f'webServer.port = {web_port}',
        '',
        '# 日志配置',
        f'log.to = "{LOG_FILE_TOML}"',
        f'log.level = "{log_level}"'
    ])

    # 添加代理配置
    if proxies:
        for proxy in proxies:
            config_lines.append('')
            config_lines.append('[[proxies]]')
            config_lines.append(f'name = "{proxy.get("name", "")}"')
            config_lines.append(f'type = "{proxy.get("type", "")}"')
            if 'localIP' in proxy:
                config_lines.append(f'localIP = "{proxy["localIP"]}"')
            if 'localPort' in proxy:
                config_lines.append(f'localPort = {proxy["localPort"]}')
            if 'remotePort' in proxy:
                config_lines.append(f'remotePort = {proxy["remotePort"]}')

    return '\n'.join(config_lines)
