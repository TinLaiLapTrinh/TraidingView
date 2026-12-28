"""Hạn mức token trợ lý AI mỗi ngày của từng tài khoản (người dùng chốt 28/12/2026: không giới hạn model, giới hạn token).

- Đếm theo ngày giờ Việt Nam (đặt lại lúc 0:00). Admin không giới hạn; client: users.ai_token_limit, trống thì AI_TOKEN_LIMIT
  trong .env; 0 là không cho dùng trợ lý.
- Số token lấy từ mô hình khi mô hình báo (Gemini gửi usageMetadata; NVIDIA gửi usage nếu model có). Không có thì ước tính
  1 token ≈ CHARS_PER_TOKEN ký tự trên lời dặn, ngữ cảnh, câu hỏi và câu trả lời, ghi thêm một lần vào cột estimated. Chữ Việt có
  dấu tốn token hơn tiếng Anh (~4 ký tự một token), nên lấy 3 ký tự: ước tính hơi cao hơn thật, không thấp hơn.
- Kiểm trước khi gửi câu hỏi: đã dùng hết hạn mức thì báo 429. Chưa biết trước câu trả lời dài bao nhiêu nên câu cuối có thể làm
  vượt hạn mức một chút.
"""

import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .. import db
from ..models import AiUsage

VN_TZ = timezone(timedelta(hours=7))
CHARS_PER_TOKEN = 3
_lock = threading.Lock()  # hai câu trả lời của cùng người xong cùng lúc: không chèn trùng dòng (user_id, day)


class QuotaError(Exception):
    """Hết hạn mức: app đổi thành 429."""


def today():
    return datetime.now(VN_TZ).date()


def limit_of(user, default):
    """Số token mỗi ngày; None = không giới hạn (admin)."""
    if user.role == "admin":
        return None
    return user.ai_token_limit if user.ai_token_limit is not None else default


def used(user_id, day=None):
    row = db.session.get(AiUsage, (user_id, day or today()))
    return int(row.tokens) if row else 0


def summary(user, default):
    limit, spent = limit_of(user, default), used(user.id)
    return {"limit": limit, "used": spent, "left": None if limit is None else max(0, limit - spent), "day": today().isoformat()}


def check(user, default):
    limit = limit_of(user, default)
    if limit is None:
        return
    if limit <= 0:
        raise QuotaError("Tài khoản chưa được dùng trợ lý AI: liên hệ quản trị viên")
    spent = used(user.id)
    if spent >= limit:
        raise QuotaError(f"Đã dùng hết hạn mức trợ lý AI hôm nay ({spent:,} / {limit:,} token). Hạn mức tính lại lúc 0:00 giờ Việt Nam."
                         .replace(",", "."))


def estimate(*texts):
    return sum(len(t or "") for t in texts) // CHARS_PER_TOKEN + 1


def record(user_id, tokens, estimated=False):
    """Cộng token của một câu trả lời vào ngày hôm nay. Người gọi đang ở trong app context."""
    tokens = max(0, int(tokens or 0))
    day = today()
    with _lock:
        row = db.session.get(AiUsage, (user_id, day))
        if row is None:
            row = AiUsage(user_id=user_id, day=day, tokens=0, requests=0, estimated=0)
            db.session.add(row)
        row.tokens = int(row.tokens or 0) + tokens
        row.requests = int(row.requests or 0) + 1
        row.estimated = int(row.estimated or 0) + (1 if estimated else 0)
        db.session.commit()


def history(user_ids=None, days=7):
    """[{user_id, day, tokens, requests, estimated}] của `days` ngày gần nhất, mới nhất trước."""
    since = today() - timedelta(days=max(1, days) - 1)
    stmt = select(AiUsage).where(AiUsage.day >= since)
    if user_ids is not None:
        stmt = stmt.where(AiUsage.user_id.in_(user_ids))
    rows = db.session.scalars(stmt.order_by(AiUsage.day.desc(), AiUsage.user_id)).all()
    return [{"user_id": r.user_id, "day": r.day.isoformat(), "tokens": int(r.tokens), "requests": r.requests,
             "estimated": r.estimated} for r in rows]
