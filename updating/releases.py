#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查询公开 GitHub Release，并流式下载经过大小和 SHA-256 校验的更新包。"""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.request import Request

from app_info import APP_VERSION, GITHUB_REPOSITORY
from .transport import (
    TemporaryNetworkError, UpdateCancelled, UpdateError, check_cancelled, open_response,
    open_url, read_response, retry_network, validate_https_url,
)

MAX_DOWNLOAD_BYTES = 256 * 1024 * 1024
MAX_METADATA_BYTES = 2 * 1024 * 1024
RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases"
RELEASES_WEB = f"https://github.com/{GITHUB_REPOSITORY}/releases"
USER_AGENT = f"AD-OneLine/{APP_VERSION}"


def parse_version(value):
    """按数字比较两段或三段版本号，避免将 1.9 错判为高于 1.10。"""
    if not isinstance(value, str):
        raise UpdateError("版本号必须是字符串")
    match = re.fullmatch(r"[vV]?([0-9]{1,6})\.([0-9]{1,6})(?:\.([0-9]{1,6}))?", value)
    if match is None:
        raise UpdateError("版本号必须使用 v1.57.0 或 1.57.0 格式")
    return tuple(int(part or 0) for part in match.groups())


def normalized_version(value):
    """返回不带 v 前缀的三段软件版本号。"""
    return ".".join(str(part) for part in parse_version(value))


def asset_name_for_version(version, managed=False):
    """旧附件名保持兼容，新客户端优先选择专属运行库的逐文件更新包。"""
    suffix = "-managed" if managed else ""
    return f"AD-OneLine-v{normalized_version(version)}-windows-x64{suffix}.zip"


def _validate_size(size):
    """主、备入口采用相同的完整包大小限制。"""
    if isinstance(size, bool) or not isinstance(size, int) or not (0 < size <= MAX_DOWNLOAD_BYTES):
        raise UpdateError("更新包大小无效或超过 256MB")


@dataclass(frozen=True)
class ReleaseInfo:
    """一次检测得到的稳定发行版和不可变的下载校验信息。"""

    version: str
    tag: str
    title: str
    notes: str
    page_url: str
    download_url: str
    sha256: str
    size: int
    asset_id: Optional[int] = None


def parse_release(data, current_version=APP_VERSION):
    """解析高于当前版本的稳定发行版，旧版本和预发布版本不触发升级。"""
    if not isinstance(data, dict):
        raise UpdateError("服务器返回的发行版信息无效")
    if data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name")
    version = normalized_version(tag)
    if parse_version(version) <= parse_version(current_version):
        return None
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("新版本未提供更新附件")
    asset_name = asset_name_for_version(version, managed=True)
    matches = [asset for asset in assets if isinstance(asset, dict) and asset.get("name") == asset_name]
    if not matches:
        # 保留旧 Release 的检测和下载能力；安装阶段仍要求安全的专属运行库包。
        asset_name = asset_name_for_version(version)
        matches = [asset for asset in assets if isinstance(asset, dict) and asset.get("name") == asset_name]
    if len(matches) != 1:
        raise UpdateError(f"新版本缺少唯一的完整更新包：{asset_name}")
    asset = matches[0]
    expected_url = f"{RELEASES_WEB}/download/{tag}/{asset_name}"
    if asset.get("browser_download_url") != expected_url:
        raise UpdateError("更新包地址与指定仓库或版本不一致")
    digest = asset.get("digest", "")
    if not isinstance(digest, str) or re.fullmatch(r"sha256:[0-9a-fA-F]{64}", digest) is None:
        raise UpdateError("新版本附件缺少有效的 SHA-256 校验信息，请联系作者")
    size = asset.get("size")
    _validate_size(size)
    if asset.get("state") != "uploaded":
        raise UpdateError("更新包尚未上传完成")
    asset_id = asset.get("id")
    return ReleaseInfo(
        version=version, tag=tag,
        title=str(data.get("name") or tag)[:200],
        notes=str(data.get("body") or "此版本没有填写更新说明。")[:16000],
        page_url=f"{RELEASES_WEB}/tag/{tag}",
        download_url=validate_https_url(expected_url), sha256=digest[7:].lower(), size=size,
        asset_id=asset_id if type(asset_id) is int and asset_id > 0 else None,
    )


def _asset_request(url, byte_range=None):
    """根据稳定附件地址重新请求，避免重复使用已经过期的临时下载链接。"""
    headers = {
        "User-Agent": USER_AGENT, "Accept": "application/octet-stream", "Accept-Encoding": "identity",
    }
    if byte_range:
        headers["Range"] = byte_range
    return Request(validate_https_url(url), headers=headers)


def _content_length(response):
    """仅接受十进制长度；分块传输时允许没有此响应头。"""
    value = getattr(response, "headers", {}).get("Content-Length")
    if value is None:
        return None
    if not re.fullmatch(r"[0-9]{1,12}", value):
        raise UpdateError("GitHub 返回的文件长度无效")
    return int(value)


def _read_metadata(request, limit, opener, cancelled):
    """限制版本信息和校验文件的大小，并识别中途断开的短响应。"""
    with open_response(request, opener, cancelled) as response:
        length = _content_length(response)
        if length is not None and length > limit:
            raise UpdateError("更新信息过大，已停止读取")
        raw = read_response(response, limit + 1, cancelled)
        if len(raw) > limit:
            raise UpdateError("更新信息过大，已停止读取")
        if length is not None and len(raw) < length:
            raise TemporaryNetworkError("更新信息接收不完整")
        return raw


def _fetch_api_release(current_version, opener, cancelled):
    """正常检测仍使用 GitHub 返回的最新稳定版、附件摘要与更新说明。"""
    request = Request(f"{RELEASES_API}/latest", headers={
        "Accept": "application/vnd.github+json", "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    })
    raw = _read_metadata(request, MAX_METADATA_BYTES, opener, cancelled)
    try:
        return parse_release(json.loads(raw.decode("utf-8")), current_version)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise UpdateError("GitHub 返回的更新信息无法解析，请检查网络后重新检测") from exc


def _range_total(response, start, end):
    """确认分段响应恰好覆盖所请求的区间，防止重复拼接或跳过字节。"""
    value = response.headers.get("Content-Range", "")
    match = re.fullmatch(rf"bytes {start}-{end}/([0-9]{{1,12}})", value)
    length = _content_length(response)
    if not match or (length is not None and length != end - start + 1):
        raise UpdateError("GitHub 返回的下载区间不一致，已停止下载")
    return int(match.group(1))


def _fetch_web_release(current_version, opener, cancelled):
    """API 暂时不可达时从本仓库官方最新发布页获取标签，不解析网页或使用第三方镜像。"""
    request = Request(f"{RELEASES_WEB}/latest", headers={"User-Agent": USER_AGENT})
    with open_response(request, opener, cancelled) as response:
        page_url = response.geturl()
    prefix = f"{RELEASES_WEB}/tag/"
    if not page_url.startswith(prefix):
        raise UpdateError("GitHub 备用入口未返回本仓库的正式版本，无法确认是否有更新")
    tag = page_url[len(prefix):]
    version = normalized_version(tag)
    if parse_version(version) <= parse_version(current_version):
        return None

    # 只选当前独立运行库主包；校验文件必须明确指向该包，不能降级到过渡包。
    name = asset_name_for_version(version, managed=True)
    url = f"{RELEASES_WEB}/download/{tag}/{name}"
    raw = _read_metadata(_asset_request(url + ".sha256"), 512, opener, cancelled)
    pattern = rb"([0-9a-fA-F]{64})  " + re.escape(name.encode("ascii")) + rb"(?:\r?\n)?"
    match = re.fullmatch(pattern, raw)
    if not match:
        raise UpdateError("GitHub 备用入口的 SHA-256 校验文件与更新包不匹配")
    with open_response(_asset_request(url, "bytes=0-0"), opener, cancelled) as response:
        size = _range_total(response, 0, 0) if response.status == 206 else _content_length(response)
    _validate_size(size)
    return ReleaseInfo(
        version=version, tag=tag, title=tag, page_url=page_url,
        notes=f"通过 GitHub 备用入口检测到新版本，更新说明见：\n{page_url}",
        download_url=url, sha256=match.group(1).decode("ascii").lower(), size=size,
    )


def fetch_latest_release(current_version=APP_VERSION, opener=open_url, *, cancelled=None, status=None):
    """只在短时网络故障时切换官方入口，访问限制和校验失败不视为已是最新版。"""
    def query(use_backup):
        """同一轮检测只使用一份完整的发行版信息。"""
        fetch = _fetch_web_release if use_backup else _fetch_api_release
        return fetch(current_version, opener, cancelled)

    return retry_network(query, "检测更新", True, cancelled, status)


def _download_offset(response, offset, size):
    """若服务器忽略续传请求并返回完整文件，调用方必须清空本次已写入的前缀。"""
    code = getattr(response, "status", 200)
    if code == 206:
        if _range_total(response, offset, size - 1) != size:
            raise UpdateError("续传文件大小与发行版不一致，已停止下载")
        return offset
    length = _content_length(response)
    if length is not None and length != size:
        raise UpdateError("下载文件大小与发行版不一致，已停止下载")
    return 0


def _transfer(release, output, opener, progress, cancelled, status):
    """只在本次任务内保留已写入的内容和哈希状态，所有尝试使用同一份校验信息。"""
    digest = hashlib.sha256()

    def receive(use_backup):
        """优先从已写入的位置继续下载；不支持 Range 时安全重下。"""
        nonlocal digest
        url = release.download_url
        if use_backup:
            url = f"{RELEASES_API}/assets/{release.asset_id}"
        offset = output.tell()
        request = _asset_request(url, f"bytes={offset}-" if offset else None)
        with open_response(request, opener, cancelled) as response:
            start = _download_offset(response, offset, release.size)
            if offset and not start:
                output.seek(0)
                output.truncate()
                digest = hashlib.sha256()
                if progress:
                    progress(0, release.size)
                if status:
                    status("当前网络不支持续传，正在从头下载…")
            elif offset and status:
                status(f"正在从 {offset / 1048576:.1f} MB 处继续下载…")
            while True:
                chunk = read_response(response, 256 * 1024, cancelled)
                if not chunk:
                    break
                if output.tell() + len(chunk) > release.size:
                    raise UpdateError("实际下载大小超过发行版声明的大小")
                output.write(chunk)
                digest.update(chunk)
                if progress:
                    progress(output.tell(), release.size)
        if output.tell() != release.size:
            raise TemporaryNetworkError("更新包下载不完整")

    retry_network(receive, "下载更新包", release.asset_id is not None, cancelled, status)
    check_cancelled(cancelled)
    if digest.hexdigest() != release.sha256:
        raise UpdateError("更新包 SHA-256 校验失败，请重新下载")


def download_release(release, destination, progress=None, cancelled=None, opener=open_url, *, status=None):
    """分块下载到独占的新文件，校验真实大小和摘要；最终失败或取消时只删除本次文件。"""
    destination = Path(destination)
    created = False
    check_cancelled(cancelled)
    _validate_size(release.size)
    try:
        with destination.open("xb") as output:
            created = True
            _transfer(release, output, opener, progress, cancelled, status)
    except Exception as exc:
        if created:
            destination.unlink(missing_ok=True)
        if isinstance(exc, UpdateError):
            raise
        if isinstance(exc, OSError):
            raise UpdateError("无法写入更新临时文件，请检查磁盘空间和目录权限") from exc
        raise UpdateError(f"下载更新失败：{exc}") from exc
