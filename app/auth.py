"""课堂模拟账号和单进程会话。只在服务端认定角色，令牌不进入日志、URL 或数据库。"""
import hashlib
import hmac
import os
import secrets
import threading
import time
from pathlib import Path

from fastapi import HTTPException, Request


SESSION_SECONDS = 8 * 60 * 60
GUEST = "请先登录，或重新登录已过期的账号。"


def admin_password(db_path):
    configured = os.environ.get("APP_ADMIN_PASSWORD")
    if configured:
        return configured
    if str(db_path) == ":memory:":
        return secrets.token_urlsafe(24)
    path = Path(db_path).with_suffix(".admin-key.txt")
    if not path.exists():
        with open(path, "x", encoding="utf-8",
                  opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
            f.write(secrets.token_urlsafe(16))
    key = path.read_text(encoding="utf-8").strip()
    if not key:
        raise RuntimeError("本地管理员密码文件为空，请配置 APP_ADMIN_PASSWORD。")
    return key


def verifier(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


class Sessions:
    def __init__(self, store, users, password):
        self.store = store
        self.users = {u["user_id"]: u for u in users}
        self._admin = password.encode()
        self._tokens = {}
        self._lock = threading.Lock()

    def login(self, body, *, register=False):
        uid, password = body.get("user_id"), body.get("password")
        if not isinstance(uid, str) or not isinstance(password, str) or not 1 <= len(password) <= 128:
            raise HTTPException(401, "请输入账号和密码。")
        uid = uid.strip()
        denied = HTTPException(401, "账号或密码错误。首次使用请先开通学生账号。")
        if uid == "admin":
            if register or not hmac.compare_digest(password.encode(), self._admin):
                raise denied
            profile = {"user_id": uid, "name": "审核管理员", "role": "admin"}
        else:
            if uid not in self.users:
                if register:
                    raise HTTPException(400, "请选择 u0001 至 u0320 的模拟账号。")
                raise denied
            if register:
                if len(password.strip()) < 8:
                    raise HTTPException(400, "请设置至少 8 个字符的密码。")
                salt = secrets.token_bytes(16)
                if not self.store.register(uid, salt, verifier(password, salt)):
                    raise HTTPException(409, "此编号已开通，请直接登录。")
            else:
                row = self.store.credentials(uid)
                if not row or not hmac.compare_digest(verifier(password, row["salt"]), row["verifier"]):
                    raise denied
            profile = {"user_id": uid, "name": "用户" + uid[1:], "role": "student",
                       "dept": self.users[uid]["dept"]}
        with self._lock:
            now = time.monotonic()
            self._tokens = {t: v for t, v in self._tokens.items() if v[0] > now}
            token = secrets.token_urlsafe(32)
            self._tokens[token] = (now + SESSION_SECONDS, profile)
        return {**profile, "token": token}

    def resolve(self, request, *, revoke=False):
        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(401, GUEST)
        with self._lock:
            entry = self._tokens.get(token)
            if not entry or entry[0] <= time.monotonic():
                self._tokens.pop(token, None)
                raise HTTPException(401, GUEST)
            if revoke:
                self._tokens.pop(token)
            return entry[1]


def current_user(request: Request):
    return request.app.state.sessions.resolve(request)


def require_admin(request: Request):
    profile = current_user(request)
    if profile["role"] != "admin":
        raise HTTPException(403, "仅管理员可访问此功能。")
    return profile


def require_student(request: Request):
    profile = current_user(request)
    if profile["role"] != "student" or request.app.state.benchmark:
        raise HTTPException(403, "请用学生账号进入社群，压测实例不提供此功能。")
    return profile


def recommendation_user(request: Request):
    # 旧压测客户端没有登录流程。只允许在明确启用的本机、空白压测实例读取推荐。
    if (request.app.state.benchmark and "authorization" not in request.headers
            and request.client and request.client.host in ("127.0.0.1", "::1")):
        return {"role": "benchmark"}
    return current_user(request)
