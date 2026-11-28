# -*- coding: utf-8 -*-
"""
common/client/auth.py
---------------------
认证管理器（AuthManager）

职责：
    1. 按 env 配置中的 `auth.jwt` 登录，换取 access token
    2. Token 内存缓存（带安全窗口，避免重复登录）
    3. 将 Token 注入 HttpClient session 与全局 context

配置约定（config/env/<env>.yaml）：
    auth:
      jwt:
        url: "/api/v1/auth/token/"
        token_jsonpath: "$.access"
        expire_seconds: 300

说明：
    - 账号从 `accounts.<role>` 读取，环境变量命名与 settings 一致：`API_TEST_<ENV>_ACCOUNTS__<ROLE>__USERNAME/PASSWORD`（兼容旧的 `<ENV>_<ROLE>_USER`）
    - 本类只负责「拿 Token 并注入」，用例侧的鉴权一般在 YAML 里通过
      `Authorization: "Bearer {{access_token}}"` 显式声明，便于逐个场景控制鉴权态
"""
import os
import time
import threading
import logging
from typing import Optional, Dict, Any

import yaml
from jsonpath_ng import parse as jsonpath_parse

from common.exceptions import AuthError, CredentialMissingError

logger = logging.getLogger(__name__)


class _TokenCache:
    """单个 Token 的缓存结构"""
    __slots__ = ("token", "expire_at", "raw")

    def __init__(self, token: str, expire_at: float, raw: Dict[str, Any]):
        self.token = token
        self.expire_at = expire_at
        self.raw = raw

    def is_valid(self, safety_window: int = 60) -> bool:
        return time.time() < (self.expire_at - safety_window)


class AuthManager:
    """
    认证管理器 - 负责获取、缓存、注入 Token
    """
    _token_cache: Dict[str, _TokenCache] = {}
    _lock = threading.RLock()

    def __init__(self, api_client, env: str = "test", config_dir: str = "config/env"):
        self.client = api_client
        self.env = env
        self.config_dir = config_dir
        self._env_config = self._load_env_config()

    # ============================================================
    # 配置读取
    # ============================================================
    def _load_env_config(self) -> Dict[str, Any]:
        cfg_file = os.path.join(self.config_dir, f"{self.env}.yaml")
        if not os.path.exists(cfg_file):
            raise AuthError(f"环境配置文件不存在: {cfg_file}")
        with open(cfg_file, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}

    def _get_credentials(self, role: str) -> Dict[str, str]:
        """
        获取指定角色的账号密码

        优先级（高 → 低）：
            1. 环境变量（与 settings 一致的命名）：
               API_TEST_<ENV>_ACCOUNTS__<ROLE>__USERNAME / PASSWORD
               或单下划线写法 API_TEST_<ENV>_ACCOUNTS_<ROLE>_USERNAME
            2. 历史命名（兼容）：API_TEST_<ENV>_<ROLE>_USER / PASSWORD
            3. config/env/<env>.yaml 的 accounts.<role>
        """
        from config import settings  # 延迟导入，避免 common → config 循环依赖

        role_cfg = self._env_config.get("accounts", {}).get(role, {}) or {}

        username = settings.get(f"accounts.{role}.username") or role_cfg.get("username")
        password = settings.get(f"accounts.{role}.password") or role_cfg.get("password")

        # 兼容历史命名
        legacy_prefix = f"API_TEST_{self.env.upper()}_{role.upper()}"
        username = username or os.getenv(f"{legacy_prefix}_USER")
        password = password or os.getenv(f"{legacy_prefix}_PASSWORD")

        if not username or not password:
            raise CredentialMissingError(
                f"角色 {role} 的用户名或密码缺失（env={self.env}）"
            )
        return {"username": username, "password": password}

    def _jwt_config(self) -> Dict[str, Any]:
        jwt_cfg = self._env_config.get("auth", {}).get("jwt", {})
        if not jwt_cfg:
            raise AuthError(f"环境 {self.env} 未配置 auth.jwt（登录接口）")
        return jwt_cfg

    # ============================================================
    # 获取 Token
    # ============================================================
    def get_token(self, role: str = "admin", force_refresh: bool = False) -> str:
        """获取指定角色的 access token（命中缓存则直接返回）"""
        cache_key = f"{self.env}:{role}"

        if not force_refresh:
            with self._lock:
                cached = self._token_cache.get(cache_key)
                if cached and cached.is_valid():
                    logger.debug(f"[Auth] 命中 Token 缓存: {cache_key}")
                    return cached.token

        logger.info(f"[Auth] 登录获取 Token: env={self.env}, role={role}")
        token, expire_at, raw = self._login(role)

        with self._lock:
            self._token_cache[cache_key] = _TokenCache(token, expire_at, raw)

        return token

    def _login(self, role: str):
        """调用登录接口，返回 (token, expire_at, raw)"""
        creds = self._get_credentials(role)
        jwt_cfg = self._jwt_config()

        login_url = jwt_cfg.get("url", "/api/v1/auth/token/")
        content_type = jwt_cfg.get("content_type", "application/json")
        token_jsonpath = jwt_cfg.get("token_jsonpath", "$.access")
        expire_seconds = jwt_cfg.get("expire_seconds", 300)

        payload = {
            "username": creds["username"],
            "password": creds["password"],
        }

        logger.debug(f"[Auth] 发送登录请求到 {login_url}，用户: {payload['username']}")
        resp = self.client.post(
            login_url,
            json=payload,
            headers={"Content-Type": content_type},
        )

        if resp.status_code != 200:
            raise AuthError(
                f"登录接口 HTTP 状态异常: {resp.status_code}, body={resp.text[:300]}"
            )

        try:
            body = resp.json()
        except Exception:
            raise AuthError(f"登录接口返回非 JSON 格式: {resp.text[:300]}")

        matches = jsonpath_parse(token_jsonpath).find(body)
        if not matches:
            raise AuthError(
                f"登录成功但未在响应中提取到 Token（{token_jsonpath}）: {body}"
            )

        token_value = str(matches[0].value)
        expire_at = time.time() + int(expire_seconds)

        logger.info(f"[Auth] 登录成功: role={role}, token={token_value[:12]}...")
        return token_value, expire_at, body

    # ============================================================
    # 注入
    # ============================================================
    def inject_token(
            self,
            role: str = "admin",
            header_name: str = "Authorization",
            scheme: str = "Bearer",
    ) -> None:
        """将 Token 注入到 session 与 context（默认 Authorization: Bearer <token>）"""
        token = self.get_token(role=role)
        header_value = f"{scheme} {token}" if scheme else token
        self.client.session.headers.update({header_name: header_value})

        from common.context import context
        context.set("token", token)
        context.set(f"token_{role}", token)
        if header_name == "Authorization":
            context.set("access_token", token)

    def inject_headers(self, role: str = "admin") -> None:
        """统一注入鉴权信息（当前仅 Bearer Token）"""
        self.inject_token(role=role)

    def clear_cache(self, role: Optional[str] = None) -> None:
        """清理 Token 缓存"""
        with self._lock:
            if role is None:
                self._token_cache.clear()
                logger.info("[Auth] 已清空全部 Token 缓存")
            else:
                keys_to_remove = [k for k in self._token_cache if role in k]
                for k in keys_to_remove:
                    del self._token_cache[k]
                logger.info(f"[Auth] 已清空角色 {role} 的 Token 缓存")
