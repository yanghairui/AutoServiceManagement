import os
import re
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.db import connections


def get_database_path():
    database = settings.DATABASES["default"]

    if database["ENGINE"] != "django.db.backends.sqlite3":
        raise RuntimeError("当前备份功能仅支持 SQLite 数据库。")

    return Path(database["NAME"]).resolve()


def check_sqlite_integrity(path):
    path = Path(path)

    if not path.is_file():
        raise FileNotFoundError(f"数据库文件不存在：{path}")

    connection = sqlite3.connect(str(path), timeout=30)

    try:
        result = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()

        return result[0] if result else "未获得完整性检查结果"
    finally:
        connection.close()


def _validate_backup_database(path):
    result = check_sqlite_integrity(path)

    if result != "ok":
        raise RuntimeError(f"数据库完整性检查未通过：{result}")

    connection = sqlite3.connect(str(path), timeout=30)

    try:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }

        if "django_migrations" not in tables:
            raise RuntimeError(
                "备份文件缺少 Django 迁移记录，不是有效的系统数据库。"
            )

        if "accounts_user" not in tables:
            raise RuntimeError(
                "备份文件缺少系统用户表，不能用于恢复。"
            )
    finally:
        connection.close()


def _copy_database(source_path, destination_path):
    source = sqlite3.connect(str(source_path), timeout=30)
    destination = sqlite3.connect(str(destination_path), timeout=30)

    try:
        source.backup(destination)
        destination.commit()
    finally:
        destination.close()
        source.close()


def _remove_sqlite_sidecars(database_path):
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(database_path) + suffix)

        if sidecar.exists():
            sidecar.unlink()


def _prepare_current_database_for_replace(database_path):
    connections.close_all()

    if database_path.exists():
        current = sqlite3.connect(str(database_path), timeout=30)

        try:
            journal_mode = current.execute(
                "PRAGMA journal_mode"
            ).fetchone()[0]

            if str(journal_mode).lower() == "wal":
                result = current.execute(
                    "PRAGMA wal_checkpoint(TRUNCATE)"
                ).fetchone()

                if result and result[0] != 0:
                    raise RuntimeError(
                        "当前数据库 WAL 检查点未完成，已取消恢复。"
                    )
        finally:
            current.close()

    connections.close_all()
    _remove_sqlite_sidecars(database_path)


def create_database_backup():
    database_path = get_database_path()

    if not database_path.is_file():
        raise FileNotFoundError(
            "当前数据库文件不存在，无法备份。"
        )

    backup_dir = Path(settings.BASE_DIR) / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    final_path = backup_dir / f"autoservice_{timestamp}.sqlite3"
    temp_path = backup_dir / f".{final_path.name}.tmp"

    try:
        _copy_database(database_path, temp_path)
        _validate_backup_database(temp_path)
        os.replace(temp_path, final_path)
    except Exception:
        if temp_path.exists():
            temp_path.unlink()
        raise

    return final_path


def get_valid_backup_path(filename):
    if not isinstance(filename, str):
        raise FileNotFoundError("备份文件不存在。")

    if (
        Path(filename).name != filename
        or not re.fullmatch(
            r"autoservice_[A-Za-z0-9_-]+\.sqlite3",
            filename,
        )
    ):
        raise FileNotFoundError("备份文件不存在。")

    backup_dir = (
        Path(settings.BASE_DIR) / "backups"
    ).resolve()

    backup_path = (backup_dir / filename).resolve()

    if (
        backup_path.parent != backup_dir
        or not backup_path.is_file()
    ):
        raise FileNotFoundError("备份文件不存在。")

    return backup_path


def restore_database_backup(filename):
    backup_path = get_valid_backup_path(filename)

    # 第一关：检查目标备份。
    _validate_backup_database(backup_path)

    # 第二关：备份当前数据库，作为自动回滚依据。
    safety_backup = create_database_backup()

    database_path = get_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)

    temp_handle = tempfile.NamedTemporaryFile(
        prefix="autoservice_restore_",
        suffix=".sqlite3",
        dir=str(database_path.parent),
        delete=False,
    )

    temp_path = Path(temp_handle.name)
    temp_handle.close()

    try:
        # 先复制到临时数据库，不直接碰当前数据库。
        _copy_database(backup_path, temp_path)

        # 第三关：替换之前验证临时数据库。
        _validate_backup_database(temp_path)

        _prepare_current_database_for_replace(database_path)

        # 原子替换。
        os.replace(temp_path, database_path)

        try:
            # 第四关：验证替换后的正式数据库。
            _validate_backup_database(database_path)

        except Exception as restore_error:
            # 正式数据库验证失败，使用安全备份自动回滚。
            rollback_handle = tempfile.NamedTemporaryFile(
                prefix="autoservice_rollback_",
                suffix=".sqlite3",
                dir=str(database_path.parent),
                delete=False,
            )

            rollback_path = Path(rollback_handle.name)
            rollback_handle.close()

            try:
                _copy_database(safety_backup, rollback_path)
                _validate_backup_database(rollback_path)

                _prepare_current_database_for_replace(database_path)

                os.replace(rollback_path, database_path)

                _validate_backup_database(database_path)

            except Exception as rollback_error:
                raise RuntimeError(
                    "数据库恢复后的验证失败，自动回滚也未能完成。"
                    f"原始错误：{restore_error}；"
                    f"回滚错误：{rollback_error}。"
                    f"请保留安全备份：{safety_backup.name}"
                ) from rollback_error

            finally:
                if rollback_path.exists():
                    rollback_path.unlink()

            raise RuntimeError(
                "恢复后的数据库验证失败，已自动恢复原数据库。"
                f"安全备份：{safety_backup.name}"
            ) from restore_error

    finally:
        if temp_path.exists():
            temp_path.unlink()

    return safety_backup
