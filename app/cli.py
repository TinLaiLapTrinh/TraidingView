"""Lệnh CLI thu thập dữ liệu cổ phiếu trong nước.

    flask refresh-universe                 # danh sách mã -> symbols
    flask refresh-candles [--limit N] [--full] [--symbols TMB,CLM]   # nến ngày -> candles
    flask refresh-fundamentals [--caps-only]     # cơ bản -> fundamentals; --caps-only: chỉ lấp vốn hóa trống
    flask refresh-sectors [--codes BDS_TM,NGAN_HANG]   # chỉ số nhóm ngành tính sẵn -> sectors, sector_candles
    flask refresh-foreign [--sessions 60] [--force]   # khối ngoại từng phiên (VNDirect) -> foreign_flows
    flask dnse-watch FPT HPG [--seconds N]       # xem giá realtime DNSE trên terminal
    flask db-info                                # DB đang dùng (MySQL/SQLite) + số dòng mỗi bảng
    flask create-admin EMAIL [--name ..] [--google-only]   # tạo admin (hoặc nâng tài khoản có sẵn lên admin)

(Cần FLASK_APP=run.py, ví dụ: `py -m flask --app run.py refresh-universe`.)
"""

import time
from datetime import datetime

import click
from flask import current_app
from flask.cli import with_appcontext

from .services import collector, store


@click.command("refresh-universe")
@with_appcontext
def refresh_universe_cmd():
    """Lấy danh sách mã -> bảng symbols.

    VN: dùng VNDirect finfo (đủ cả 3 sàn, ~1.5k mã). Thị trường khác: TradingView.
    """
    market = current_app.config.get("DEFAULT_MARKET", "vietnam")
    if market == "vietnam":
        history = current_app.extensions["history"]
        n = collector.refresh_universe_vn(history)
        src = "VNDirect, 3 sàn"
    else:
        tv = current_app.extensions["tradingview"]
        n = collector.refresh_universe(tv, market=market)
        src = "TradingView"
    click.echo(f"Universe ({src}) xong: {n} mã. Tổng symbols = {store.symbol_count()}")
    if market == "vietnam":
        from .services import groups

        counts = groups.refresh_groups(current_app.extensions["history"])
        click.echo(f"Đã gán nhóm ngành: {len(counts)} nhóm (xem chi tiết: flask refresh-groups)")


@click.command("refresh-fundamentals")
@click.option(
    "--no-vnd-fill",
    is_flag=True,
    default=False,
    help="Bỏ bước lấp mã TradingView không phủ bằng VNDirect.",
)
@click.option("--caps-only", is_flag=True, default=False, help="Chỉ lấp vốn hóa còn trống bằng VNDirect (không gọi TradingView).")
@with_appcontext
def refresh_fundamentals_cmd(no_vnd_fill, caps_only):
    """Dữ liệu cơ bản/định giá -> bảng fundamentals.

    Chính: TradingView (đủ ngành, EV/EBITDA, PEG cho ~1.2k mã lớn). Phụ: VNDirect lấp
    các mã TradingView không phủ (UPCOM nhỏ) và vốn hóa còn trống để đảm bảo đầy đủ.
    """
    if caps_only:
        _fill_caps()
        return
    tv = current_app.extensions["tradingview"]
    market = current_app.config.get("DEFAULT_MARKET", "vietnam")
    n = collector.refresh_fundamentals(tv, market=market)
    click.echo(f"Fundamentals (TradingView) xong: {n} mã. Tổng = {store.fundamental_count()}")

    if no_vnd_fill:
        return
    missing = store.tickers_without_fundamentals()
    if missing:
        click.echo(f"Lấp {len(missing)} mã TradingView không phủ bằng VNDirect...")
        history = current_app.extensions["history"]
        res = collector.refresh_fundamentals_vnd(history, missing, progress=click.echo)
        click.echo(
            f"VNDirect fill xong: ok={res['ok']} fail={res['fail']}. "
            f"Tổng fundamentals = {store.fundamental_count()}"
        )
    else:
        click.echo("Không còn mã thiếu fundamentals.")
    _fill_caps()


def _fill_caps():
    """Lấp vốn hóa còn trống (RRG chọn mã đầu ngành theo vốn hóa)."""
    tickers = store.tickers_without_market_cap()
    if not tickers:
        click.echo("Không còn mã trống vốn hóa.")
        return
    click.echo(f"Lấp vốn hóa cho {len(tickers)} mã bằng VNDirect...")
    res = collector.fill_market_caps(current_app.extensions["history"], tickers, progress=click.echo)
    click.echo(f"Lấp vốn hóa xong: ok={res['ok']} fail={res['fail']}.")


@click.command("refresh-candles")
@click.option("--limit", type=int, default=None, help="Chỉ chạy N mã đầu (để thử nhanh).")
@click.option(
    "--full/--incremental",
    default=False,
    help="full = toàn bộ lịch sử; incremental = chỉ cập nhật gần đây (mặc định).",
)
@click.option("--symbols", default="", help="Chỉ các mã này, cách nhau dấu phẩy (VD nạp lại --full các mã lệch giá điều chỉnh).")
@with_appcontext
def refresh_candles_cmd(limit, full, symbols):
    """Nạp/cập nhật nến ngày (VNDirect) cho các mã -> bảng candles."""
    history = current_app.extensions["history"]
    wanted = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    symbols = store.active_symbols()
    if wanted:
        unknown = sorted(set(wanted) - set(symbols))
        if unknown:
            raise click.BadParameter(f"Không có mã đang giao dịch: {', '.join(unknown)}", param_hint="--symbols")
        symbols = [s for s in symbols if s in set(wanted)]
    if not symbols:
        click.echo("Chưa có mã nào. Chạy 'flask refresh-universe' trước.")
        return
    if limit:
        symbols = symbols[:limit]
    click.echo(f"Backfill {len(symbols)} mã ({'full' if full else 'incremental'})...")
    res = collector.backfill_candles(history, symbols, incremental=not full, progress=click.echo)
    click.echo(
        f"Xong: ok={res['ok']} fail={res['fail']} rows~{res['rows']} nạp lại vì giá điều chỉnh đổi={res['reloaded']}. "
        f"Tổng candles = {store.candle_count()}"
    )
    click.echo("Biểu đồ nhóm ngành vẫn là bản tính trước đó: chạy 'flask refresh-sectors' để tính lại.")


@click.command("dnse-watch")
@click.argument("symbols", nargs=-1, required=True)
@click.option("--seconds", type=float, default=0, help="Dừng sau N giây (mặc định: tới khi Ctrl+C).")
@with_appcontext
def dnse_watch_cmd(symbols, seconds):
    """In giá khớp lệnh realtime (WebSocket DNSE) ra terminal. Ví dụ: flask dnse-watch FPT HPG"""
    rt = current_app.extensions.get("dnse")
    if rt is None:
        raise click.ClickException("Chưa cấu hình DNSE_API_KEY / DNSE_API_SECRET trong .env")
    # Nhận cả "FPT" lẫn "HOSE:FPT".
    syms = sorted({s.split(":")[-1].strip().upper() for s in symbols if s.strip()})
    sub = rt.subscribe({s: s for s in syms})
    deadline = time.monotonic() + seconds if seconds > 0 else None
    last_status = None

    def vnd(v, signed=False):
        if v is None:
            return "—"
        return (f"{v:+,}" if signed else f"{v:,}").replace(",", ".")

    click.echo(f"Theo dõi {', '.join(syms)} (Ctrl+C để dừng)...")
    try:
        while deadline is None or time.monotonic() < deadline:
            dirty, _ = sub.wait(1.0)
            status = rt.status()
            if status != last_status:
                last_status = status
                click.echo(f"[DNSE] {status['state']}" + (f": {status['error']}" if status["error"] else ""))
            for sym in sorted(dirty):
                q = rt.quote(sym)
                if not q:
                    continue
                at = datetime.fromtimestamp(q["time"] / 1000).strftime("%H:%M:%S") if q["time"] else "--:--:--"
                pct = f"{q['change_pct']:+.2f}%" if q["change_pct"] is not None else "—"
                click.echo(
                    f"{at}  {sym:<6} {vnd(q['price']):>9}  {vnd(q['change'], True):>8} ({pct})"
                    f"  KL {vnd(q['volume'])}  TC {vnd(q['ref'])}"
                )
    except KeyboardInterrupt:
        pass
    finally:
        rt.unsubscribe(sub)
        rt.close()


@click.command("refresh-groups")
@with_appcontext
def refresh_groups_cmd():
    """Gán nhóm ngành kiểu CTCK (Họ Vin, Ngân hàng, BĐS_KCN...) cho mọi mã -> symbols.group_name."""
    from .services import groups

    counts = groups.refresh_groups(current_app.extensions["history"])
    for name in sorted(counts, key=groups.order_key):
        click.echo(f"{name:<26} {counts[name]:>5}")
    click.echo(f"Tổng: {sum(counts.values())} mã, {len(counts)} nhóm")
    click.echo("Biểu đồ nhóm ngành vẫn dùng thành viên cũ: chạy 'flask refresh-sectors' để tính lại.")


@click.command("refresh-sectors")
@click.option("--codes", default="", help="Chỉ các nhóm này, cách nhau dấu phẩy (vd. BDS_TM,NGAN_HANG)")
@with_appcontext
def refresh_sectors_cmd(codes):
    """Tính lại chỉ số nhóm ngành (NGANH:...) từ kho nến rồi lưu -> sectors, sector_candles. Chạy sau refresh-candles."""
    wanted = [c.strip().upper() for c in codes.split(",") if c.strip()] or None
    started = time.monotonic()
    try:
        done = current_app.extensions["sector_index"].refresh(wanted)
    except ValueError as ex:
        raise click.BadParameter(str(ex), param_hint="--codes")
    for code, members, candles in done:
        click.echo(f"{code:<26} {members:>3} mã  {candles:>5} nến")
    click.echo(f"Xong {len(done)} nhóm sau {time.monotonic() - started:.0f} giây")


@click.command("refresh-foreign")
@click.option("--sessions", default=60, show_default=True, help="Số phiên gần nhất của kho nến cần có khối ngoại")
@click.option("--force", is_flag=True, help="Nạp lại cả phiên đã có")
@with_appcontext
def refresh_foreign_cmd(sessions, force):
    """Khối ngoại mua bán từng phiên của mọi mã (VNDirect, mỗi phiên một lần gọi) -> foreign_flows. Bộ lọc dùng cho tiêu chí
    khối ngoại N phiên, % sở hữu nước ngoài, room còn lại."""
    started = time.monotonic()
    res = collector.refresh_foreign(current_app.extensions["history"], sessions=sessions, force=force, progress=click.echo)
    click.echo(f"Xong sau {time.monotonic() - started:.0f} giây: nạp {res['ok']} phiên, có sẵn {res['skip']}, lỗi {res['fail']}")


@click.command("db-info")
@with_appcontext
def db_info_cmd():
    """In DB đang dùng (theo DB_BACKEND trong .env, che mật khẩu), revision migration, số dòng mỗi bảng."""
    from sqlalchemy import func, inspect, select, table, text

    from . import database_label, db

    click.echo(f"DB_BACKEND : {current_app.config.get('DB_BACKEND') or '(trống)'}")
    click.echo(f"Kết nối    : {database_label(current_app)}")
    tables = sorted(inspect(db.engine).get_table_names())
    if not tables:
        click.echo("Chưa có bảng nào: chạy `flask --app run.py db upgrade`.")
        return
    if "alembic_version" in tables:
        rev = db.session.execute(text("SELECT version_num FROM alembic_version")).scalar()
        click.echo(f"Migration  : {rev}")
    for name in tables:
        if name == "alembic_version":
            continue
        n = db.session.scalar(select(func.count()).select_from(table(name)))
        click.echo(f"  {name:<14} {n:>12,}")


@click.command("create-admin")
@click.argument("email")
@click.option("--name", default="", help="Tên hiển thị")
@click.option("--password", default=None, help="Bỏ trống để gõ ẩn (không lưu vào lịch sử lệnh)")
@click.option("--google-only", is_flag=True,
              help="Không đặt mật khẩu: chỉ đăng nhập bằng Google với email này (bỏ mật khẩu cũ nếu tài khoản chưa là admin)")
@click.option("--claim/--no-claim", default=None,
              help="Gán chat trợ lý AI từ trước khi có tài khoản cho admin này (mặc định: có, nếu là admin đầu tiên)")
@with_appcontext
def create_admin_cmd(email, name, password, google_only, claim):
    """Tạo tài khoản admin (dùng ngay, không chờ duyệt), hoặc nâng tài khoản có sẵn lên admin và mở khóa.

    Admin đầu tiên phải tạo bằng lệnh này: tài khoản tự đăng ký luôn chờ admin duyệt."""
    from .services import auth

    if not google_only and password is None:
        password = click.prompt("Mật khẩu", hide_input=True, confirmation_prompt="Gõ lại mật khẩu")
    first = auth.active_admins() == 0
    try:
        user = auth.create_admin(email, None if google_only else password, name or None)
    except ValueError as ex:
        raise click.BadParameter(str(ex)) from None
    click.echo(f"Admin: {user.email} (id {user.id})" + ("" if user.password_hash else ", chỉ đăng nhập bằng Google"))
    if claim or (claim is None and first):
        click.echo(f"Đã gán {auth.claim_legacy(user)} chat trợ lý AI cũ cho tài khoản này")


def register_cli(app):
    app.cli.add_command(db_info_cmd)
    app.cli.add_command(create_admin_cmd)
    app.cli.add_command(refresh_groups_cmd)
    app.cli.add_command(refresh_sectors_cmd)
    app.cli.add_command(refresh_universe_cmd)
    app.cli.add_command(refresh_fundamentals_cmd)
    app.cli.add_command(refresh_candles_cmd)
    app.cli.add_command(dnse_watch_cmd)
    app.cli.add_command(refresh_foreign_cmd)
