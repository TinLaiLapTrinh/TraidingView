"""Chọn DB theo DB_BACKEND (resolve_database_uri) — không kết nối DB thật."""

import os

import pytest

from app import PROJECT_ROOT, create_app, database_label, resolve_database_uri
from app.config import Config

MYSQL = "mysql+pymysql://root:secret@localhost:3306/stockboard"


def resolve(tmp_path, **cfg):
    return resolve_database_uri(cfg, str(tmp_path))


def test_mysql_uses_database_url(tmp_path):
    assert resolve(tmp_path, DB_BACKEND="mysql", DATABASE_URL=MYSQL) == MYSQL


def test_backend_is_case_and_space_insensitive(tmp_path):
    assert resolve(tmp_path, DB_BACKEND="  MySQL ", DATABASE_URL=MYSQL) == MYSQL


def test_mysql_without_url_fails_instead_of_falling_back(tmp_path):
    with pytest.raises(RuntimeError, match="DATABASE_URL trống"):
        resolve(tmp_path, DB_BACKEND="mysql", DATABASE_URL="")


def test_mysql_with_non_mysql_url_fails(tmp_path):
    with pytest.raises(RuntimeError, match="không phải MySQL"):
        resolve(tmp_path, DB_BACKEND="mysql", DATABASE_URL="sqlite:///x.db")


def test_sqlite_ignores_database_url_and_defaults_to_instance(tmp_path):
    uri = resolve(tmp_path, DB_BACKEND="sqlite", DATABASE_URL=MYSQL)
    assert uri == "sqlite:///" + os.path.join(str(tmp_path), "stockboard.db")


def test_sqlite_path_absolute(tmp_path):
    db_file = tmp_path / "sub" / "my.db"
    uri = resolve(tmp_path, DB_BACKEND="sqlite", SQLITE_PATH=str(db_file))
    assert uri == f"sqlite:///{db_file}"
    assert db_file.parent.is_dir()  # tự tạo thư mục chứa file


def test_sqlite_relative_path_is_from_project_root(tmp_path):
    uri = resolve(tmp_path, DB_BACKEND="sqlite", SQLITE_PATH="instance/stockboard.db")
    assert uri == "sqlite:///" + os.path.join(PROJECT_ROOT, "instance/stockboard.db")


def test_blank_backend_keeps_old_behaviour(tmp_path):
    assert resolve(tmp_path, DB_BACKEND="", DATABASE_URL=MYSQL) == MYSQL
    assert resolve(tmp_path, DATABASE_URL=None).startswith("sqlite:///")


def test_invalid_backend_fails(tmp_path):
    with pytest.raises(RuntimeError, match="không hợp lệ"):
        resolve(tmp_path, DB_BACKEND="postgres", DATABASE_URL=MYSQL)


def test_create_app_uses_backend_and_hides_password(tmp_path):
    cfg = type("C", (Config,), {"DB_BACKEND": "mysql", "DATABASE_URL": MYSQL, "DNSE_API_KEY": ""})
    app = create_app(cfg)
    assert app.config["SQLALCHEMY_DATABASE_URI"] == MYSQL
    label = database_label(app)
    assert "secret" not in label and label.startswith("mysql+pymysql://root:***@localhost")


def test_db_info_command_on_sqlite(tmp_path):
    from app import db

    cfg = type("C", (Config,), {
        "DB_BACKEND": "sqlite", "SQLITE_PATH": str(tmp_path / "t.db"),
        "DNSE_API_KEY": "", "VPS_ENABLED": False,
    })
    app = create_app(cfg)
    with app.app_context():
        db.create_all()
    out = app.test_cli_runner().invoke(args=["db-info"]).output
    assert "DB_BACKEND : sqlite" in out and "t.db" in out and "candles" in out
