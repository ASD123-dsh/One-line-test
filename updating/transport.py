#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""更新网络传输：限制官方地址，仅对短时网络故障进行可取消的重试。"""

import ssl
import time
from http.client import HTTPException, IncompleteRead, RemoteDisconnected
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

NETWORK_TIMEOUT_SECONDS = 15
ALLOWED_HOSTS = frozenset((
    "api.github.com", "github.com", "release-assets.githubusercontent.com",
    "objects.githubusercontent.com", "github-releases.githubusercontent.com",
))


class UpdateError(Exception):
    """向用户显示可理解的更新失败原因。"""


class UpdateCancelled(UpdateError):
    """用户主动取消更新，不作为程序错误处理。"""


class TemporaryNetworkError(UpdateError):
    """可恢复的连接异常；校验失败、文件错误和用户取消不属于此类。"""


def validate_https_url(url):
    """仅允许官方 GitHub HTTPS 地址，重定向也不能降低为明文下载。"""
    if not isinstance(url, str):
        raise UpdateError("更新下载地址无效")
    try:
        parsed = urlsplit(url)
        valid = (
            parsed.scheme == "https" and parsed.hostname in ALLOWED_HOSTS
            and parsed.port in (None, 443) and parsed.username is None
            and parsed.password is None and not parsed.fragment
        )
    except ValueError as exc:
        raise UpdateError("更新下载地址无效") from exc
    if not valid:
        raise UpdateError("更新地址必须使用官方 GitHub HTTPS 域名")
    return url


class SafeRedirectHandler(HTTPRedirectHandler):
    """下载附件允许 GitHub 官方存储重定向，拒绝其他域名。"""

    def redirect_request(self, request, fp, code, message, headers, new_url):
        """在跟随重定向之前校验目标，避免下载到非指定来源。"""
        validate_https_url(new_url)
        return super().redirect_request(request, fp, code, message, headers, new_url)


def open_url(request):
    """使用系统证书和网络代理，并限制每次网络操作的超时。"""
    validate_https_url(request.full_url)
    return build_opener(SafeRedirectHandler()).open(
        request, timeout=NETWORK_TIMEOUT_SECONDS
    )


def check_cancelled(cancelled):
    """在分块操作之间响应用户取消。"""
    if cancelled is not None and cancelled():
        raise UpdateCancelled("已取消更新")


def _network_error(exc):
    """区分临时断线和应立即停止的错误，不把重定向签名或代理信息显示在界面上。"""
    if isinstance(exc, HTTPError):
        exc.close()
        if exc.code in (403, 429):
            return UpdateError(f"GitHub 访问受到限制（HTTP {exc.code}），请稍后重新检测")
        if exc.code == 404:
            return UpdateError("GitHub 未找到对应的发行版或附件（HTTP 404），请稍后重新检测")
        if exc.code in (408, 500, 502, 503, 504) and not (exc.headers or {}).get("Retry-After"):
            return TemporaryNetworkError(f"GitHub 服务暂时不可用（HTTP {exc.code}）")
        return UpdateError(f"GitHub 请求失败（HTTP {exc.code}），请稍后重新检测")
    reason = exc.reason if isinstance(exc, URLError) else exc
    if isinstance(reason, (ssl.SSLEOFError, RemoteDisconnected, IncompleteRead)):
        return TemporaryNetworkError("连接中断")
    if isinstance(reason, ssl.SSLError):
        return UpdateError("GitHub 安全连接验证失败，请检查系统时间和网络证书")
    if isinstance(reason, TimeoutError):
        return TemporaryNetworkError("连接超时")
    if isinstance(reason, HTTPException):
        return UpdateError("GitHub 返回了无效的网络响应")
    return TemporaryNetworkError("无法连接 GitHub")


def open_response(request, opener, cancelled):
    """只捕获建立网络连接时的异常，不把本地磁盘写入失败当成断网。"""
    check_cancelled(cancelled)
    validate_https_url(request.full_url)
    try:
        response = opener(request)
    except (OSError, HTTPException) as exc:
        raise _network_error(exc) from exc
    try:
        validate_https_url(response.geturl())
        check_cancelled(cancelled)
        code = getattr(response, "status", 200)
        if code != 200 and not (code == 206 and request.has_header("Range")):
            raise UpdateError(f"GitHub 返回了意外的响应（HTTP {code}）")
    except Exception:
        response.close()
        raise
    return response


def read_response(response, limit, cancelled):
    """读取一块数据，遇到半途断线时保留调用方已确认写入的部分。"""
    check_cancelled(cancelled)
    try:
        return response.read(limit)
    except (OSError, HTTPException) as exc:
        raise _network_error(exc) from exc


def retry_network(operation, stage, has_backup, cancelled, status):
    """最多尝试三次，第二次优先切换官方入口；退避期间仍响应取消。"""
    # 以 100 ms 为一步，首次立即请求，之后分别等待 0.5 秒和 1 秒。
    delays = (0, 5, 10)
    for attempt, steps in enumerate(delays, start=1):
        check_cancelled(cancelled)
        use_backup = has_backup and attempt == 2
        if steps:
            route = "切换到 GitHub 备用入口" if use_backup else "重试原入口"
            if status:
                status(f"{stage}遇到网络问题，{route}（{attempt}/{len(delays)}）…")
            for _ in range(steps):
                check_cancelled(cancelled)
                time.sleep(0.1)
            check_cancelled(cancelled)
        try:
            return operation(use_backup)
        except TemporaryNetworkError as exc:
            check_cancelled(cancelled)
            if attempt == len(delays):
                raise UpdateError(f"{exc}（已尝试 {attempt} 次），请检查网络后重新检测。") from exc
