"""
内测版有效期保护模块 (Beta Expiry Guard)
用于对外邀请内测阶段的轻量防滥用控制：
1. 纯本地校验，不强制联网，不收集任何隐私或照片信息；
2. 仅在打包发布的冻结版本 (sys.frozen) 或显式开启 KEEPCUT_ENFORCE_BETA_EXPIRY=1 时强制生效，
   本地开发环境默认放行以免影响开发调试；
3. 内置单调时钟记录防简单系统时间回拨；磁盘不可写时安全降级不崩溃。
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
from typing import Optional

from utils.app_paths import data_dir, resource_path

# 默认内测有效天数 (打包脚本 tools/build_release.py 会写入精确的 beta_stamp.json)
DEFAULT_BETA_VALID_DAYS = 30
# 到期前多少天在状态栏给出温和提醒
EXPIRY_WARNING_DAYS = 7


@dataclass(frozen=True)
class BetaStatus:
    enforced: bool
    expired: bool
    expiry_date: date
    days_remaining: int
    clock_tampered: bool = False


def _load_stamp_expiry() -> date:
    """读取发布包内嵌的到期日 (packaging/build 时自动写入 assets/beta_stamp.json)"""
    override = os.environ.get("KEEPCUT_BETA_EXPIRY_DATE", "").strip()
    if override:
        try:
            return date.fromisoformat(override)
        except ValueError:
            pass

    stamp_file = resource_path("assets", "beta_stamp.json")
    if stamp_file.exists():
        try:
            data = json.loads(stamp_file.read_text(encoding="utf-8"))
            exp_str = str(data.get("expiry_date", "")).strip()
            if exp_str:
                return date.fromisoformat(exp_str)
        except Exception:
            pass

    return date.today() + timedelta(days=DEFAULT_BETA_VALID_DAYS)


def _check_and_update_monotonic_clock(now_utc: datetime, clock_file: Path) -> bool:
    """
    记录本机观测到的最高 UTC 时间戳，防止通过将系统日期大幅回拨来绕过测试有效期。
    允许 24 小时内的正常时区/NTP 微调，超过 24 小时回拨视为时钟异常。
    """
    now_ts = int(now_utc.timestamp())
    tampered = False
    highest_ts = now_ts

    if clock_file.exists():
        try:
            prev = json.loads(clock_file.read_text(encoding="utf-8"))
            prev_ts = int(prev.get("max_utc_ts", 0))
            if prev_ts > now_ts + 86400:
                tampered = True
                highest_ts = prev_ts
            else:
                highest_ts = max(prev_ts, now_ts)
        except Exception:
            pass

    tmp_path = None
    try:
        clock_file.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=clock_file.parent,
            prefix="clock", suffix=".tmp", delete=False
        ) as tf:
            tmp_path = Path(tf.name)
            json.dump({"max_utc_ts": highest_ts}, tf)
        os.replace(tmp_path, clock_file)
    except OSError:
        pass
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    return tampered


def check_beta_status(
    today: Optional[date] = None,
    clock_file: Optional[Path] = None,
    force_enforce: Optional[bool] = None,
) -> BetaStatus:
    """
    检查当前内测版本有效期状态。
    """
    if force_enforce is not None:
        enforced = bool(force_enforce)
    else:
        enforced = bool(getattr(sys, "frozen", False)) or os.environ.get("KEEPCUT_ENFORCE_BETA_EXPIRY") == "1"

    expiry_date = _load_stamp_expiry()
    now_utc = datetime.now(timezone.utc)
    curr_date = today if today is not None else now_utc.date()
    days_remaining = (expiry_date - curr_date).days

    if not enforced:
        return BetaStatus(
            enforced=False,
            expired=False,
            expiry_date=expiry_date,
            days_remaining=days_remaining,
            clock_tampered=False,
        )

    c_file = Path(clock_file) if clock_file else (data_dir() / ".beta_clock.json")
    tampered = _check_and_update_monotonic_clock(
        datetime(curr_date.year, curr_date.month, curr_date.day, tzinfo=timezone.utc) if today else now_utc,
        c_file,
    )
    expired = (days_remaining < 0) or tampered
    return BetaStatus(
        enforced=True,
        expired=expired,
        expiry_date=expiry_date,
        days_remaining=days_remaining,
        clock_tampered=tampered,
    )


def write_beta_stamp(dest_file: Path, valid_days: int = DEFAULT_BETA_VALID_DAYS) -> date:
    """供发布脚本 tools/build_release.py 调用，在构建阶段固化内测到期日期"""
    built_on = date.today()
    expiry = built_on + timedelta(days=max(1, int(valid_days)))
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    dest_file.write_text(
        json.dumps(
            {
                "built_date": built_on.isoformat(),
                "valid_days": int(valid_days),
                "expiry_date": expiry.isoformat(),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return expiry
