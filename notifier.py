"""
300英雄宅基地自动任务工具 - 掉线通知推送模块

基于 OneBot v11 HTTP API（go-cqhttp / astrbot 兼容），只需配置一个完整 URL 即可推送：

    notify_url: "http://127.0.0.1:3000/send_private_msg?user_id=1406497296&access_token=xxx"

发送时仅在 URL 上追加 message 参数，原有的 user_id / access_token 原样保留。
参考：https://docs.go-cqhttp.org/api/#基础传输

设计原则：
- 尽力而为：推送失败只记日志，绝不抛出异常影响主流程
- 短超时：避免通知卡住任务执行
- 本地地址自动绕过系统代理（HTTP_PROXY 环境下 127.0.0.1 直连）
"""
import ipaddress
from datetime import datetime
from typing import List, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

from logger import logger
from config_manager import Config


# 需要脱敏的查询参数（日志里不打印明文 token）
_SENSITIVE_KEYS = {"access_token", "token", "secret", "key"}


def mask_url(url: str) -> str:
    """隐藏 URL 中的敏感参数值，用于日志输出"""
    try:
        parts = urlsplit(url)
        if not parts.query:
            return url
        pairs = parse_qsl(parts.query, keep_blank_values=True)
        masked = [
            (k, "***" if k.lower() in _SENSITIVE_KEYS else v)
            for k, v in pairs
        ]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(masked), parts.fragment))
    except Exception:
        return "<invalid url>"


def should_bypass_proxy(url: str) -> bool:
    """判断是否应绕过系统代理
    
    本机地址与内网地址（OneBot 通常部署在局域网/本机）直连，
    否则环境变量里的 HTTP_PROXY 会把请求导向外部代理导致推送失败。
    """
    try:
        host = urlsplit(url).hostname
    except Exception:
        return False
    if not host:
        return False
    host = host.strip("[]").lower()
    if host == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False     # 域名（如公网 astrbot）走正常网络/代理
    return ip.is_loopback or ip.is_private


def _now() -> str:
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


class Notifier:
    """OneBot v11 消息推送器（未配置 notify_url 时所有发送为空操作）"""

    def __init__(self, config: Config):
        self.config = config
        self.url = (config.notify_url or "").strip()
        self.timeout = config.notify_timeout
        self._session = requests.Session()
        # 本机/内网地址直连，避免被 HTTP_PROXY 等环境代理拦截
        if self.url and should_bypass_proxy(self.url):
            self._session.trust_env = False

    @property
    def enabled(self) -> bool:
        return bool(self.url)

    def send(self, message: str) -> bool:
        """
        发送一条文本消息

        Args:
            message: 消息正文（纯文本，换行用 \\n）

        Returns:
            是否推送成功（仅用于日志，不影响主流程）
        """
        if not self.enabled:
            return False

        try:
            response = self._session.get(
                self.url,
                params={"message": message},
                timeout=self.timeout
            )
            if self._is_ok(response):
                logger.info(f"通知推送成功: {mask_url(self.url)}")
                return True
            logger.warning(
                f"通知推送失败 (HTTP {response.status_code}): "
                f"{response.text[:200] if response.text else '<empty>'}"
            )
            return False
        except Exception as e:
            # 通知属于附加能力，任何异常都不向外抛出
            logger.warning(f"通知推送异常（不影响任务执行）: {e}")
            return False

    @staticmethod
    def _is_ok(response: requests.Response) -> bool:
        """按 OneBot v11 响应格式判断是否成功（兼容非 JSON 响应）"""
        if not (200 <= response.status_code < 300):
            return False
        try:
            data = response.json()
        except ValueError:
            return True     # 非标准响应，以 HTTP 状态码为准
        if isinstance(data, dict):
            if data.get("retcode") not in (None, 0):
                return False
            if data.get("status") not in (None, "ok", "async"):
                return False
        return True

    def send_offline(self, account_name: str, reason: str,
                     role_name: Optional[str] = None) -> bool:
        """推送掉线通知"""
        lines: List[str] = [
            "【300英雄宅基地】⚠️ 账号掉线",
            "",
            f"账号：{account_name}",
        ]
        if role_name:
            lines.append(f"角色：{role_name}")
        lines.extend([
            f"原因：{reason}",
            f"时间：{_now()}",
        ])
        return self.send("\n".join(lines))

    def send_error(self, account_name: str, error: object,
                   role_name: Optional[str] = None) -> bool:
        """推送脚本执行异常通知（非掉线类故障）"""
        lines: List[str] = [
            "【300英雄宅基地】❌ 脚本执行异常",
            "",
            f"账号：{account_name}",
        ]
        if role_name:
            lines.append(f"角色：{role_name}")
        lines.extend([
            f"异常：{error}",
            f"时间：{_now()}",
        ])
        return self.send("\n".join(lines))

    def send_summary(self, total: int, success: int,
                     failed: List[str]) -> bool:
        """推送运行汇总（需开启 notify_on_success）"""
        lines: List[str] = [
            "【300英雄宅基地】📋 每日任务执行完毕",
            "",
            f"账号总数：{total}",
            f"成功：{success}",
            f"失败：{len(failed)}",
        ]
        if failed:
            lines.append(f"失败账号：{'、'.join(failed)}")
        lines.append(f"时间：{_now()}")
        return self.send("\n".join(lines))


# 多账号共用一个推送器（复用 HTTP 连接）
_shared_notifier: Optional[Notifier] = None


def get_notifier(config: Config) -> Notifier:
    """获取共享的推送器实例"""
    global _shared_notifier
    if _shared_notifier is None or _shared_notifier.config is not config:
        _shared_notifier = Notifier(config)
    return _shared_notifier
