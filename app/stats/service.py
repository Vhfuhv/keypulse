from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from app.storage.repository import StatsRepository


Scope = Literal["today", "week", "month", "year", "all"]


@dataclass(frozen=True)
class Period:
    start: str | None
    end: str | None


# Every scope is aligned to whole days, so day-level questions are answered
# from the daily rollup tables, hourly/punch-card ones from ``hourly_totals``,
# and minute-level ones from ``minute_totals``.
DAY = "day"
HOUR = "hour_start"
MINUTE = "minute_start"

# Categories for ``kind_breakdown``, in display order.
KIND_LETTER = "字母"
KIND_SPACE = "空格 · 回车 · Tab"
KIND_NUMBER = "数字"
KIND_DELETE = "删除"
KIND_MODIFIER = "修饰键"
KIND_OTHER = "符号 · 导航 · 功能键"
KIND_CATEGORIES = (KIND_LETTER, KIND_SPACE, KIND_NUMBER, KIND_DELETE, KIND_MODIFIER, KIND_OTHER)
KPM_TIERS = ("轻度 (<40/分)", "匀速 (40–120/分)", "高速 (120–240/分)", "爆发 (>240/分)")


class StatsService:
    def __init__(self, repo: StatsRepository) -> None:
        self.repo = repo

    def period(self, scope: Scope, now: datetime | None = None) -> Period:
        now = now or datetime.now()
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

    def summary(self, scope: Scope, now: datetime | None = None, include_peak: bool = True) -> dict:
        now = now or datetime.now()
        period = self.period(scope, now=now)
        day_where, day_params = _where(period, DAY, "count > 0"), _params(period, DAY)
        minute_where, minute_params = _where(period, MINUTE, "count > 0"), _params(period, MINUTE)

        # One compact scan of daily_key_counts derives totals, key rankings,
        # heatmap counts, and category composition together.
        key_rows = self.repo.fetchall(
            f"""
            SELECT key_code,
                   MAX(key_label) AS key_label,
                   MAX(key_type) AS key_type,
                   SUM(count) AS total
            FROM daily_key_counts {day_where}
            GROUP BY key_code
            HAVING total > 0
            """,
            day_params,
        )
        total = 0
        backspace = 0
        delete_count = 0
        heatmap: dict[str, int] = {}
        by_label: dict[str, int] = {}
        categories = dict.fromkeys(KIND_CATEGORIES, 0)
        for row in key_rows:
            code = row["key_code"]
            label = row["key_label"]
            kind = row["key_type"]
            count = int(row["total"])
            total += count
            heatmap[code] = count
            by_label[label] = by_label.get(label, 0) + count
            categories[_kind_category(code, kind)] += count
            if code == "Backspace":
                backspace += count
            elif code == "Delete":
                delete_count += count

        top_key = min(by_label.items(), key=lambda kv: (-kv[1], kv[0])) if by_label else ("-", 0)
        least_key = min(by_label.items(), key=lambda kv: (kv[1], kv[0])) if by_label else ("-", 0)

        active_days = self._scalar(
            f"SELECT COUNT(DISTINCT day) FROM daily_key_counts {day_where}",
            day_params,
        )
        active_minutes = self._scalar(
            f"SELECT COUNT(*) FROM minute_totals {minute_where}",
            minute_params,
        )
        combo_total = self._scalar(
            f"SELECT COALESCE(SUM(count), 0) FROM daily_combo_counts {day_where}",
            day_params,
        )
        symbol_total = self._scalar(
            f"SELECT COALESCE(SUM(count), 0) FROM daily_symbol_counts {day_where}",
            day_params,
        )
        peak = (
            self.repo.fetchall(
                f"""
                SELECT minute_start, count AS total
                FROM minute_totals {minute_where}
                ORDER BY total DESC, minute_start ASC
                LIMIT 1
                """,
                minute_params,
            )
            if include_peak
            else []
        )
        return {
            "total": total,
            "unique_keys": len(heatmap),
            "active_minutes": active_minutes,
            "active_days": active_days,
            "combo_total": combo_total,
            "symbol_total": symbol_total,
            "top_key": top_key,
            "least_key": least_key,
            "top_combo": _first_name_count(self.top_combos(scope, 1, now=now)),
            "top_symbol": _first_name_count(self.top_symbols(scope, 1, now=now)),
            "backspace": backspace,
            "delete_count": delete_count,
            # Both Backspace and Delete count as "deleting".
            "delete_rate": ((backspace + delete_count) / total) if total else 0,
            "peak_minute": (peak[0]["minute_start"], peak[0]["total"]) if peak else ("-", 0),
            "heatmap": heatmap,
            "kind_breakdown": list(categories.items()),
        }

    def today_brief(self, now: datetime | None = None) -> tuple[int, tuple[str, int]]:
        """Cheap subset of ``summary("today")`` for the tray menu."""
        now = now or datetime.now()
        period = self.period("today", now=now)
        total = self._scalar(
            f"SELECT COALESCE(SUM(count), 0) FROM daily_key_counts {_where(period, DAY, 'count > 0')}",
            _params(period, DAY),
        )
        return total, _first_name_count(self.top_keys("today", 1, now=now))

    def top_keys(self, scope: Scope, limit: int = 20, now: datetime | None = None) -> list[tuple[str, int]]:
        period = self.period(scope, now=now)
        return [
            (row["key_label"], int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT key_label, SUM(count) AS total
                FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                GROUP BY key_label
                HAVING total > 0
                ORDER BY total DESC, key_label ASC
                LIMIT ?
                """,
                (*_params(period, DAY), limit),
            )
        ]

    def least_keys(self, scope: Scope, limit: int = 20, now: datetime | None = None) -> list[tuple[str, int]]:
        period = self.period(scope, now=now)
        return [
            (row["key_label"], int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT key_label, SUM(count) AS total
                FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                GROUP BY key_label
                HAVING total > 0
                ORDER BY total ASC, key_label ASC
                LIMIT ?
                """,
                (*_params(period, DAY), limit),
            )
        ]

    def top_combos(self, scope: Scope, limit: int = 20, now: datetime | None = None) -> list[tuple[str, int]]:
        period = self.period(scope, now=now)
        return [
            (row["combo_name"], int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT combo_name, SUM(count) AS total
                FROM daily_combo_counts {_where(period, DAY, 'count > 0')}
                GROUP BY combo_name
                HAVING total > 0
                ORDER BY total DESC, combo_name ASC
                LIMIT ?
                """,
                (*_params(period, DAY), limit),
            )
        ]

    def top_symbols(self, scope: Scope, limit: int = 20, now: datetime | None = None) -> list[tuple[str, int]]:
        period = self.period(scope, now=now)
        return [
            (row["symbol"], int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT symbol, SUM(count) AS total
                FROM daily_symbol_counts {_where(period, DAY, 'count > 0')}
                GROUP BY symbol
                HAVING total > 0
                ORDER BY total DESC, symbol ASC
                LIMIT ?
                """,
                (*_params(period, DAY), limit),
            )
        ]

    def heatmap_counts(self, scope: Scope, now: datetime | None = None) -> dict[str, int]:
        period = self.period(scope, now=now)
        return {
            row["key_code"]: int(row["total"])
            for row in self.repo.fetchall(
                f"""
                SELECT key_code, SUM(count) AS total
                FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                GROUP BY key_code
                """,
                _params(period, DAY),
            )
        }

    def hourly_counts(self, scope: Scope, now: datetime | None = None) -> list[tuple[str, int]]:
        period = self.period(scope, now=now)
        totals = {
            row["hour"]: row["total"]
            for row in self.repo.fetchall(
                f"""
                SELECT substr(hour_start, 12, 2) AS hour, SUM(count) AS total
                FROM hourly_totals {_where(period, HOUR, 'count > 0')}
                GROUP BY hour
                ORDER BY hour
                """,
                _params(period, HOUR),
            )
        }
        return [(f"{hour:02d}:00", int(totals.get(f"{hour:02d}", 0))) for hour in range(24)]

    def trend_counts(self, scope: Scope, now: datetime | None = None) -> list[tuple[str, int]]:
        """Return the appropriate x-axis granularity for the selected scope."""
        now = now or datetime.now()
        if scope == "today":
            return self.hourly_counts(scope, now=now)
        if scope == "week":
            start = _parse_period_start(self.period(scope, now=now))
            return self._daily_series(start, 7)
        if scope == "month":
            start = _parse_period_start(self.period(scope, now=now))
            end = start.replace(day=28) + timedelta(days=4)
            end = end.replace(day=1)
            return self._daily_series(start, (end - start).days)
        if scope == "year":
            start = _parse_period_start(self.period(scope, now=now))
            return self._monthly_series(start)
        return self.hourly_counts(scope, now=now)

    def top_days(self, scope: Scope, limit: int = 5, now: datetime | None = None) -> list[tuple[str, int]]:
        if scope not in ("week", "month", "year"):
            raise ValueError("top_days only supports week, month, or year scopes")
        period = self.period(scope, now=now)
        return [
            (_day_label(row["day"], scope), int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT day, SUM(count) AS total
                FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                GROUP BY day
                HAVING total > 0
                ORDER BY total DESC, day DESC
                LIMIT ?
                """,
                (*_params(period, DAY), limit),
            )
        ]

    def top_months(self, limit: int = 5, now: datetime | None = None) -> list[tuple[str, int]]:
        period = self.period("year", now=now)
        return [
            (_month_label(row["month"]), int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT substr(day, 1, 7) AS month, SUM(count) AS total
                FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                GROUP BY month
                HAVING total > 0
                ORDER BY total DESC, month DESC
                LIMIT ?
                """,
                (*_params(period, DAY), limit),
            )
        ]

    def _daily_series(self, start: datetime, days: int) -> list[tuple[str, int]]:
        period = Period(_fmt(start), _fmt(start + timedelta(days=days)))
        totals = self._bucket_totals(period, "day")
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
        totals = self._bucket_totals(period, "substr(day, 1, 7)")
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
                FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                GROUP BY bucket
                """,
                _params(period, DAY),
            )
        }

    def daily_counts(self, days: int = 30, now: datetime | None = None) -> list[tuple[str, int]]:
        days = max(1, int(days))
        today = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
        start = today - timedelta(days=days - 1)
        period = Period(_fmt(start), _fmt(today + timedelta(days=1)))
        totals = self._bucket_totals(period, "day")
        return [
            ((start + timedelta(days=offset)).strftime("%m-%d"), int(totals.get((start + timedelta(days=offset)).strftime("%Y-%m-%d"), 0)))
            for offset in range(days)
        ]

    def weekday_hour_counts(self, days: int | None = None, now: datetime | None = None) -> list[list[int]]:
        """7×24 grid (Monday first) of key presses summed by weekday and hour.

        ``days`` limits the window to the last N days including today;
        ``None`` means the current calendar year.
        """
        today = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0)
        end = today + timedelta(days=1)
        if days is not None:
            start = today - timedelta(days=max(1, int(days)) - 1)
        else:
            start = today.replace(month=1, day=1)
        grid = [[0] * 24 for _ in range(7)]
        for row in self.repo.fetchall(
            """
            SELECT CAST(strftime('%w', hour_start) AS INTEGER) AS weekday,
                   CAST(substr(hour_start, 12, 2) AS INTEGER) AS hour,
                   SUM(count) AS total
            FROM hourly_totals
            WHERE hour_start >= ? AND hour_start < ? AND count > 0
            GROUP BY weekday, hour
            """,
            (_fmt(start), _fmt(end)),
        ):
            # SQLite counts Sunday as 0; the grid starts on Monday.
            grid[(int(row["weekday"]) + 6) % 7][int(row["hour"])] = int(row["total"])
        return grid

    def previous_total(self, scope: Scope, now: datetime | None = None) -> int | None:
        """Total of the previous period up to the same elapsed time.

        Today is compared with yesterday until the same clock minute, this week
        with last week until the same weekday and minute, and so on. Returns
        ``None`` when the previous window has no data to compare against.
        """
        if scope not in ("today", "week", "month", "year"):
            return None
        now = now or datetime.now()
        start = _parse_period_start(self.period(scope, now=now))
        if scope == "today":
            prev_start = start - timedelta(days=1)
        elif scope == "week":
            prev_start = start - timedelta(days=7)
        elif scope == "month":
            prev_start = (start - timedelta(days=1)).replace(day=1)
        else:
            prev_start = start.replace(year=start.year - 1)
        elapsed = now.replace(second=0, microsecond=0) - start + timedelta(minutes=1)
        prev_end = min(prev_start + max(timedelta(minutes=1), elapsed), start)
        # Sum completed days from daily_key_counts and only scan minute_totals
        # for the partial trailing day (avoids scanning whole-year minute rows).
        full_end_day = prev_end.replace(hour=0, minute=0, second=0, microsecond=0)
        total = 0
        if full_end_day > prev_start:
            total += self._scalar(
                "SELECT COALESCE(SUM(count), 0) FROM daily_key_counts WHERE day >= ? AND day < ?",
                (prev_start.strftime("%Y-%m-%d"), full_end_day.strftime("%Y-%m-%d")),
            )
            partial_start = full_end_day
        else:
            partial_start = prev_start
        if prev_end > partial_start:
            total += self._scalar(
                "SELECT COALESCE(SUM(count), 0) FROM minute_totals WHERE minute_start >= ? AND minute_start < ?",
                (_fmt(partial_start), _fmt(prev_end)),
            )
        return total or None

    def kind_breakdown(self, scope: Scope, now: datetime | None = None) -> list[tuple[str, int]]:
        """Key presses grouped into the categories shown on the overview page."""
        period = self.period(scope, now=now)
        totals = dict.fromkeys(KIND_CATEGORIES, 0)
        for row in self.repo.fetchall(
            f"""
            SELECT key_code, key_type, SUM(count) AS total
            FROM daily_key_counts {_where(period, DAY, 'count > 0')}
            GROUP BY key_code, key_type
            """,
            _params(period, DAY),
        ):
            totals[_kind_category(row["key_code"], row["key_type"])] += int(row["total"])
        return list(totals.items())

    def calendar_counts(self, year: int | None = None) -> dict[str, int]:
        """Return ``{"YYYY-MM-DD": total}`` for every recorded day of a year."""
        year = year or datetime.now().year
        period = Period(f"{year:04d}-01-01 00:00:00", f"{year + 1:04d}-01-01 00:00:00")
        return self._bucket_totals(period, "day")

    def first_record_day(self) -> str | None:
        row = self.repo.fetchall("SELECT MIN(day) FROM daily_key_counts WHERE count > 0")
        return row[0][0] if row and row[0][0] else None

    def available_years(self, now: datetime | None = None) -> list[int]:
        """Recorded calendar years (descending), always including the current year."""
        current = (now or datetime.now()).year
        years = {current}
        for row in self.repo.fetchall(
            "SELECT DISTINCT substr(day, 1, 4) AS y FROM daily_key_counts WHERE count > 0"
        ):
            if row["y"] and str(row["y"]).isdigit():
                years.add(int(row["y"]))
        return sorted(years, reverse=True)

    def streaks_and_records(self, today: date | None = None) -> dict:
        """All-time current/longest typing streaks and personal records."""
        today = today or date.today()
        rows = self.repo.fetchall(
            """
            SELECT day, SUM(count) AS total
            FROM daily_key_counts
            WHERE count > 0
            GROUP BY day
            HAVING total > 0
            ORDER BY day ASC
            """
        )
        days: list[date] = []
        best_day: tuple[str, int] | None = None
        for row in rows:
            day_str = str(row["day"])
            total = int(row["total"])
            days.append(date.fromisoformat(day_str))
            if best_day is None or total > best_day[1] or (total == best_day[1] and day_str > best_day[0]):
                best_day = (day_str, total)

        longest = 0
        run = 0
        prev: date | None = None
        for d in days:
            run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
            if run > longest:
                longest = run
            prev = d

        day_set = set(days)
        anchor = today if today in day_set else (today - timedelta(days=1) if (today - timedelta(days=1)) in day_set else None)
        current = 0
        while anchor is not None and anchor in day_set:
            current += 1
            anchor -= timedelta(days=1)

        peak_rows = self.repo.fetchall(
            """
            SELECT minute_start, count
            FROM minute_totals
            WHERE count > 0
            ORDER BY count DESC, minute_start ASC
            LIMIT 1
            """
        )
        best_minute = (str(peak_rows[0]["minute_start"]), int(peak_rows[0]["count"])) if peak_rows else None
        return {
            "current_streak": current,
            "longest_streak": longest,
            "best_day": best_day,
            "best_minute": best_minute,
        }

    def kpm_distribution(
        self,
        mode: str = "year",
        year: int | None = None,
        now: datetime | None = None,
    ) -> list[tuple[str, int]]:
        """Bucket active minutes into four KPM speed tiers."""
        now = now or datetime.now()
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow_start = today_start + timedelta(days=1)
        if mode == "today":
            period = Period(_fmt(today_start), _fmt(tomorrow_start))
        elif mode == "year":
            target_year = year or now.year
            period = Period(f"{target_year:04d}-01-01 00:00:00", f"{target_year + 1:04d}-01-01 00:00:00")
        else:
            days = max(1, int(mode)) if str(mode).isdigit() else 28
            period = Period(_fmt(today_start - timedelta(days=days - 1)), _fmt(tomorrow_start))

        buckets = [0, 0, 0, 0]
        for row in self.repo.fetchall(
            f"""
            SELECT CASE
                       WHEN count < 40 THEN 0
                       WHEN count < 120 THEN 1
                       WHEN count < 240 THEN 2
                       ELSE 3
                   END AS tier,
                   COUNT(*) AS minutes
            FROM minute_totals {_where(period, MINUTE, 'count > 0')}
            GROUP BY tier
            """,
            _params(period, MINUTE),
        ):
            buckets[int(row["tier"])] = int(row["minutes"])
        return list(zip(KPM_TIERS, buckets))

    def day_detail(self, target_day: date) -> dict:
        """Full 24-hour breakdown and top keys/combos for one calendar day."""
        day_str = target_day.isoformat()
        next_str = (target_day + timedelta(days=1)).isoformat()
        start_min = f"{day_str} 00:00:00"
        end_min = f"{next_str} 00:00:00"
        total = self._scalar(
            "SELECT COALESCE(SUM(count), 0) FROM daily_key_counts WHERE day = ? AND count > 0",
            (day_str,),
        )
        active_minutes = self._scalar(
            "SELECT COUNT(*) FROM minute_totals WHERE minute_start >= ? AND minute_start < ? AND count > 0",
            (start_min, end_min),
        )
        peak = self.repo.fetchall(
            """
            SELECT minute_start, count
            FROM minute_totals
            WHERE minute_start >= ? AND minute_start < ? AND count > 0
            ORDER BY count DESC, minute_start ASC
            LIMIT 1
            """,
            (start_min, end_min),
        )
        hour_map = {
            row["hour"]: int(row["total"])
            for row in self.repo.fetchall(
                """
                SELECT substr(hour_start, 12, 2) AS hour, SUM(count) AS total
                FROM hourly_totals
                WHERE hour_start >= ? AND hour_start < ? AND count > 0
                GROUP BY hour
                """,
                (start_min, end_min),
            )
        }
        hourly = [(f"{h:02d}:00", hour_map.get(f"{h:02d}", 0)) for h in range(24)]
        top_keys = [
            (row["key_label"], int(row["total"]))
            for row in self.repo.fetchall(
                """
                SELECT key_label, SUM(count) AS total
                FROM daily_key_counts
                WHERE day = ? AND count > 0
                GROUP BY key_label
                ORDER BY total DESC, key_label ASC
                LIMIT 5
                """,
                (day_str,),
            )
        ]
        top_combos = [
            (row["combo_name"], int(row["total"]))
            for row in self.repo.fetchall(
                """
                SELECT combo_name, SUM(count) AS total
                FROM daily_combo_counts
                WHERE day = ? AND count > 0
                GROUP BY combo_name
                ORDER BY total DESC, combo_name ASC
                LIMIT 5
                """,
                (day_str,),
            )
        ]
        return {
            "day": target_day,
            "total": total,
            "active_minutes": active_minutes,
            "peak_minute": (str(peak[0]["minute_start"]), int(peak[0]["count"])) if peak else ("-", 0),
            "hourly": hourly,
            "top_keys": top_keys,
            "top_combos": top_combos,
        }

    def top_day_dates(self, scope: Scope, limit: int = 8, now: datetime | None = None) -> list[tuple[datetime, int]]:
        """Like ``top_days`` but returns real dates so the UI can format them."""
        if scope not in ("week", "month", "year"):
            raise ValueError("top_day_dates only supports week, month, or year scopes")
        period = self.period(scope, now=now)
        return [
            (datetime.strptime(row["day"], "%Y-%m-%d"), int(row["total"]))
            for row in self.repo.fetchall(
                f"""
                SELECT day, SUM(count) AS total
                FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                GROUP BY day
                HAVING total > 0
                ORDER BY total DESC, day DESC
                LIMIT ?
                """,
                (*_params(period, DAY), limit),
            )
        ]

    def month_stats(self, year: int | None = None) -> list[tuple[int, int, int]]:
        """Return ``(month, total, active_days)`` for months with data, in order."""
        year = year or datetime.now().year
        period = Period(f"{year:04d}-01-01 00:00:00", f"{year + 1:04d}-01-01 00:00:00")
        return [
            (int(row["month"][5:7]), int(row["total"]), int(row["days"]))
            for row in self.repo.fetchall(
                f"""
                SELECT month, SUM(total) AS total, COUNT(*) AS days
                FROM (
                    SELECT substr(day, 1, 7) AS month, day, SUM(count) AS total
                    FROM daily_key_counts {_where(period, DAY, 'count > 0')}
                    GROUP BY day
                    HAVING total > 0
                )
                GROUP BY month
                ORDER BY month
                """,
                _params(period, DAY),
            )
        ]

    def cleanup_retention(self, days: int, now: datetime | None = None) -> None:
        if days <= 0:
            return
        # Cut at midnight so minute tables and daily rollups stay consistent.
        cutoff = (now or datetime.now()).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days)
        self.repo.delete_before_day(cutoff.strftime("%Y-%m-%d"))

    def _scalar(self, query: str, params: tuple = ()) -> int:
        row = self.repo.fetchall(query, params)
        return int(row[0][0]) if row and row[0][0] is not None else 0


def _fmt(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:00")


def _where(period: Period, column: str, extra: str | None = None) -> str:
    clauses: list[str] = []
    if period.start:
        clauses.append(f"{column} >= ?")
    if period.end:
        clauses.append(f"{column} < ?")
    if extra:
        clauses.append(extra)
    return "WHERE " + " AND ".join(clauses) if clauses else ""


def _params(period: Period, column: str) -> tuple:
    """Bounds for ``_where``; daily tables compare on the date part only."""
    params: list[str] = []
    for bound in (period.start, period.end):
        if bound:
            params.append(bound[:10] if column == DAY else bound)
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


def _kind_category(code: str, kind: str) -> str:
    if code in ("Space", "Enter", "Tab"):
        return KIND_SPACE
    if code in ("Backspace", "Delete"):
        return KIND_DELETE
    if kind == "letter":
        return KIND_LETTER
    if kind in ("number", "numpad"):
        return KIND_NUMBER
    if kind == "modifier" or code == "CapsLock":
        return KIND_MODIFIER
    return KIND_OTHER
