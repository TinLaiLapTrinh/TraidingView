"""Đăng nhập, đăng ký bằng Google (OAuth 2.0 authorization code + PKCE): nơi duy nhất gọi Google. Route ở routes/auth.py.

Cấu hình (Google Cloud Console > APIs & Services > Credentials > Create credentials > OAuth client ID, loại Web application):
- Authorized JavaScript origins: địa chỉ mở trang, vd http://127.0.0.1:5000
- Authorized redirect URIs: <địa chỉ trang>/auth/google/callback (hoặc đúng GOOGLE_REDIRECT_URI nếu đặt)
rồi điền GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET vào .env. Thiếu một trong hai thì trang Đăng nhập không hiện nút Google.
127.0.0.1 và localhost là hai địa chỉ khác nhau với Google: mở trang đúng địa chỉ đã khai.

Luồng: /auth/google tạo state (chống trang khác giả lượt đăng nhập) và code_verifier (PKCE), giữ trong cookie phiên đã ký của
Flask, rồi chuyển sang trang chọn tài khoản của Google; Google gọi lại /auth/google/callback kèm code; server đổi code lấy token ở
oauth2.googleapis.com (kèm client secret và code_verifier), rồi đọc email, tên ở endpoint userinfo bằng access token vừa nhận.
Đọc qua userinfo (HTTPS, trực tiếp từ Google) nên không phải tự kiểm chữ ký id_token.
"""

import base64
import hashlib
import secrets
from urllib.parse import urlencode

import requests

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
SCOPES = "openid email profile"


class GoogleError(Exception):
    """Google lỗi hoặc từ chối: trang Đăng nhập hiện lời báo."""


def _challenge(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")


class GoogleOAuth:
    def __init__(self, client_id, client_secret, timeout=10):
        self.client_id, self.client_secret, self.timeout = client_id, client_secret, timeout

    @property
    def enabled(self):
        return bool(self.client_id and self.client_secret)

    @staticmethod
    def new_flow():
        return {"state": secrets.token_urlsafe(24), "verifier": secrets.token_urlsafe(48)}

    def authorize_url(self, redirect_uri, state, verifier):
        params = {
            "client_id": self.client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPES, "state": state,
            "code_challenge": _challenge(verifier), "code_challenge_method": "S256", "prompt": "select_account",
            "access_type": "online",
        }
        return f"{AUTH_URL}?{urlencode(params)}"

    def _json(self, method, url, **kwargs):
        try:
            resp = requests.request(method, url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            raise GoogleError(f"Không kết nối được Google: {exc.__class__.__name__}") from exc
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if resp.status_code != 200:
            detail = data.get("error_description") or data.get("error") if isinstance(data, dict) else None
            raise GoogleError(f"Google báo lỗi {resp.status_code}" + (f": {detail}" if detail else ""))
        if not isinstance(data, dict):
            raise GoogleError("Google trả dữ liệu không đọc được")
        return data

    def user_from_code(self, code, redirect_uri, verifier):
        """{sub, email, email_verified, name} của người vừa chọn tài khoản Google."""
        token = self._json("POST", TOKEN_URL, data={
            "code": code, "client_id": self.client_id, "client_secret": self.client_secret, "redirect_uri": redirect_uri,
            "grant_type": "authorization_code", "code_verifier": verifier,
        })
        access = token.get("access_token")
        if not access:
            raise GoogleError("Google không trả access token")
        info = self._json("GET", USERINFO_URL, headers={"Authorization": f"Bearer {access}"})
        return {k: info.get(k) for k in ("sub", "email", "email_verified", "name")}
