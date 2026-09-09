from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from app.storage.repository import StatsRepository


Scope = Literal["today", "week", "month", "year", "all"]


@dataclass(frozen=True)
class Period:
    start: str | None
    end: str | None


class StatsService:
    def __init__(self, repo: StatsRepository) -> None:
        self.repo = repo

    def period(self, scope: Scope) -> Period:
        now = datetime.now()
        if scope == "today":
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + timedelta(days=1)
            return Period(_fmt(start), _fmt(end))
        if scope == "week":
            start = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + timedelta(days=7)
            return Period(_fmt(start), _fmt(end))
        if scope == "month":
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if start.month == 12:
                end = start.replace(year=start.year + 1, month=1)
            else:
                end = start.replace(month=start.month + 1)
            return Period(_fmt(start), _fmt(end))
        if scope == "year":
            start = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            end = start.replace(year=start.year + 1)
            return Period(_fmt(start), _fmt(end))
        return Period(None, None)

    def summary(self, scope: Scope) -> dict:
        period = self.period(scope)
        params = _params(period)
        total = self._scalar(
            f"SELECT COALESCE(SUM(count), 0) FROM key_counts {_where(period)}",
            params,
        )
        unique_keys = self._scalar(
            f"SELECT COUNT(DISTINCT key_code) FROM key_counts {_where(period)}",
            params,
        )
        active_minutes = self._scalar(
            f"SELECT COUNT(DISTINCT minute_start) FROM key_counts {_where(period)}",
            params,
        )
        active_days = self._scalar(
            f"SELECT COUNT(DISTINCT substr(minute_start, 1, 10)) FROM key_counts {_where(period)}",
            params,
        )
        combo_total = self._scalar(
            f"SELECT COALESCE(SUM(count), 0) FROM combo_counts {_where(period)}",
            params,
        )
        symbol_total = self._scalar(
            f"SELECT COALESCE(SUM(count), 0) FROM symbol_counts {_where(period)}",
            params,
        )
        backspace = self._scalar(
            f"SELECT COALESCE(SUM(count), 0) FROM key_counts {_where(period, 'key_code = ?')}",
            (*params, "Backspace"),
        )
        top_key = self.top_keys(scope, 1)
        least_key = self.least_keys(scope, 1)
        top_combo = self.top_combos(scope, 1)
        top_symbol = self.top_symbols(scope, 1)
        peak = self.repo.fetchall(
            f"""
            SELECT minute_start, SUM(count) AS total
            FROM key_counts {_where(period)}
            GROUP BY minute_start
            ORDER BY total DESC
            LIMIT 1
            """,
            params,
        )
        return {
            "total": total,
            "unique_keys": unique_keys,
            "active_minutes": active_minutes,
            "active_days": active_days,
            "combo_total": combo_total,
            "symbol_total": symbol_total,
            "top_key": _first_name_count(top_key),
            "least_key": _first_name_count(least_key),
            "top_combo": _first_name_count(top_combo),
            "top_symbol": _first_name_count(top_symbol),
            "delete_rate": (backspace / total) if total else 0,
            "peak_minute": (peak[0]["minute_start"], peak[0]["total"]) if peak else ("-", 0),
        }

    def top_keys(self, scope: Scope, limit: int = 20) -> list[tuple[str, int]]:
        period = self.period(scope)
        return [
            (row["key_label"], row["total"])
            for row in self.repo.fetchall(
                f"""
                SELECT key_label, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY key_code, key_label
                ORDER BY total DESC
                LIMIT ?
                """,
                (*_params(period), limit),
            )
        ]

    def least_keys(self, scope: Scope, limit: int = 20) -> list[tuple[str, int]]:
        period = self.period(scope)
        return [
            (row["key_label"], row["total"])
            for row in self.repo.fetchall(
                f"""
                SELECT key_label, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY key_code, key_label
                HAVING total > 0
                ORDER BY total ASC
                LIMIT ?
                """,
                (*_params(period), limit),
            )
        ]

    def top_combos(self, scope: Scope, limit: int = 20) -> list[tuple[str, int]]:
        period = self.period(scope)
        return [
            (row["combo_name"], row["total"])
            for row in self.repo.fetchall(
                f"""
                SELECT combo_name, SUM(count) AS total
                FROM combo_counts {_where(period)}
                GROUP BY combo_name
                ORDER BY total DESC
                LIMIT ?
                """,
                (*_params(period), limit),
            )
        ]

    def top_symbols(self, scope: Scope, limit: int = 20) -> list[tuple[str, int]]:
        period = self.period(scope)
        return [
            (row["symbol"], row["total"])
            for row in self.repo.fetchall(
                f"""
                SELECT symbol, SUM(count) AS total
                FROM symbol_counts {_where(period)}
                GROUP BY symbol
                ORDER BY total DESC
                LIMIT ?
                """,
                (*_params(period), limit),
            )
        ]

    def heatmap_counts(self, scope: Scope) -> dict[str, int]:
        period = self.period(scope)
        return {
            row["key_code"]: row["total"]
            for row in self.repo.fetchall(
                f"""
                SELECT key_code, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY key_code
                """,
                _params(period),
            )
        }

    def hourly_counts(self, scope: Scope) -> list[tuple[str, int]]:
        period = self.period(scope)
        totals = {
            row["hour"]: row["total"]
            for row in self.repo.fetchall(
                f"""
                SELECT substr(minute_start, 12, 2) AS hour, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY hour
                ORDER BY hour
                """,
                _params(period),
            )
        }
        return [(f"{hour:02d}:00", int(totals.get(f"{hour:02d}", 0))) for hour in range(24)]

    def trend_counts(self, scope: Scope) -> list[tuple[str, int]]:
        """Return the appropriate x-axis granularity for the selected scope."""
        if scope == "today":
            return self.hourly_counts(scope)
        if scope == "week":
            start = _parse_period_start(self.period(scope))
            return self._daily_series(start, 7)
        if scope == "month":
            start = _parse_period_start(self.period(scope))
            end = start.replace(day=28) + timedelta(days=4)
            end = end.replace(day=1)
            return self._daily_series(start, (end - start).days)
        if scope == "year":
            start = _parse_period_start(self.period(scope))
            return self._monthly_series(start)
        return self.hourly_counts(scope)

    def top_days(self, scope: Scope, limit: int = 5) -> list[tuple[str, int]]:
        if scope not in ("week", "month", "year"):
            raise ValueError("top_days only supports week, month, or year scopes")
        period = self.period(scope)
        return [
            (_day_label(row["day"], scope), int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT substr(minute_start, 1, 10) AS day, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY day
                ORDER BY total DESC, day DESC
                LIMIT ?
                """,
                (*_params(period), limit),
            )
        ]

    def top_months(self, limit: int = 5) -> list[tuple[str, int]]:
        period = self.period("year")
        return [
            (_month_label(row["month"]), int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT substr(minute_start, 1, 7) AS month, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY month
                ORDER BY total DESC, month DESC
                LIMIT ?
                """,
                (*_params(period), limit),
            )
        ]

    def _daily_series(self, start: datetime, days: int) -> list[tuple[str, int]]:
        period = Period(_fmt(start), _fmt(start + timedelta(days=days)))
        totals = self._bucket_totals(period, "substr(minute_start, 1, 10)")
        return [
            (
                (start + timedelta(days=offset)).strftime("%m-%d"),
                int(totals.get((start + timedelta(days=offset)).strftime("%Y-%m-%d"), 0)),
            )
            for offset in range(days)
        ]

    def _monthly_series(self, start: datetime) -> list[tuple[str, int]]:
        end = start.replace(year=start.year + 1)
        period = Period(_fmt(start), _fmt(end))
        totals = self._bucket_totals(period, "substr(minute_start, 1, 7)")
        return [
            (
                f"{month}月",
                int(totals.get(f"{start.year:04d}-{month:02d}", 0)),
            )
            for month in range(1, 13)
        ]

    def _bucket_totals(self, period: Period, expression: str) -> dict[str, int]:
        return {
            row["bucket"]: int(row["total"])
            for row in self.repo.fetchall(
                f"""
                SELECT {expression} AS bucket, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY bucket
                """,
                _params(period),
            )
        }

    def daily_counts(self, days: int = 30) -> list[tuple[str, int]]:
        start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
        period = Period(_fmt(start), None)
        totals = {
            row["day"]: row["total"]
            for row in self.repo.fetchall(
                f"""
                SELECT substr(minute_start, 1, 10) AS day, SUM(count) AS total
                FROM key_counts {_where(period)}
                GROUP BY day
                ORDER BY day
                """,
                _params(period),
            )
        }
        return [
            ((start + timedelta(days=offset)).strftime("%m-%d"), int(totals.get((start + timedelta(days=offset)).strftime("%Y-%m-%d"), 0)))
            for offset in range(days)
        ]

    def cleanup_retention(self, days: int) -> None:
        if days <= 0:
            return
        cutoff = datetime.now().replace(second=0, microsecond=0) - timedelta(days=days)
        self.repo.delete_before(_fmt(cutoff))

    def _scalar(self, query: str, params: tuple = ()) -> int:
        row = self.repo.fetchall(query, params)
        return int(row[0][0]) if row else 0


def _fmt(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:00")


def _where(period: Period, extra: str | None = None) -> str:
    clauses: list[str] = []
    if period.start:
        clauses.append("minute_start >= ?")
    if period.end:
        clauses.append("minute_start < ?")
    if extra:
        clauses.append(extra)
    return "WHERE " + " AND ".join(clauses) if clauses else ""


def _params(period: Period) -> tuple:
    params: list[str] = []
    if period.start:
        params.append(period.start)
    if period.end:
        params.append(period.end)
    return tuple(params)


def _parse_period_start(period: Period) -> datetime:
    if not period.start:
        raise ValueError("a bounded period is required")
    return datetime.strptime(period.start, "%Y-%m-%d %H:%M:00")


def _day_label(day: str, scope: Scope) -> str:
    value = datetime.strptime(day, "%Y-%m-%d")
    if scope == "week":
        return f"{value:%m月%d日} {_weekday_label(value.weekday())}"
    return f"{value:%m月%d日}"


def _weekday_label(index: int) -> str:
    return ("周一", "周二", "周三", "周四", "周五", "周六", "周日")[index]


def _month_label(month: str) -> str:
    return f"{int(month[5:7])}月"


def _first_name_count(items: list[tuple[str, int]]) -> tuple[str, int]:
    return items[0] if items else ("-", 0)
