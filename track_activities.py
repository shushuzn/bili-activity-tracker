#!/usr/bin/env python3
"""公开活动信息整理与截止提醒工具。

合规边界：只读取本地 CSV，不发起任何 B 站账号相关请求，不自动参与活动。
"""
from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "activities.csv"
REMIND_DAYS = 7


@dataclass
class Activity:
    name: str
    category: str
    end_date: date
    url: str
    eligibility: str
    priority: int
    notes: str
    reward_summary: str = ""
    reward_verified_at: str = ""

    @property
    def days_left(self) -> int:
        return (self.end_date - date.today()).days

    @property
    def status(self) -> str:
        if self.days_left < 0:
            return "EXPIRED"
        if self.days_left <= REMIND_DAYS:
            return "REMIND"
        return "WATCH"


def parse_date(value: str) -> date:
    return datetime.strptime(value.strip(), "%Y-%m-%d").date()


def load_activities() -> list[Activity]:
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"未找到 {CSV_PATH}，可复制 activities.example.csv")

    activities: list[Activity] = []
    with CSV_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if not row.get("name"):
                continue
            activities.append(
                Activity(
                    name=row["name"].strip(),
                    category=row.get("category", "").strip(),
                    end_date=parse_date(row["end_date"]),
                    url=row.get("url", "").strip(),
                    eligibility=row.get("eligibility", "").strip(),
                    priority=int(row.get("priority", "3") or "3"),
                    notes=row.get("notes", "").strip(),
                    reward_summary=row.get("reward_summary", "").strip(),
                    reward_verified_at=row.get("reward_verified_at", "").strip(),
                )
            )
    return activities


def format_row(activity: Activity) -> str:
    return (
        f"{activity.status:<7} | 剩余 {activity.days_left:>3} 天 | "
        f"优先级 {activity.priority} | {activity.end_date} | "
        f"{activity.category} | {activity.name}\n"
        f"        条件：{activity.eligibility}\n"
        f"        链接：{activity.url}\n"
        f"        备注：{activity.notes}"
        + (f"\n        已核对奖励（{activity.reward_verified_at}）：{activity.reward_summary}" if activity.reward_summary and activity.reward_verified_at else "")
    )


def main() -> int:
    try:
        activities = load_activities()
    except Exception as exc:
        print(f"读取活动表失败：{exc}", file=sys.stderr)
        return 1

    activities.sort(key=lambda a: (-a.priority, a.days_left, a.end_date))
    print(f"今日：{date.today().isoformat()}；到期前 {REMIND_DAYS} 天内进入 REMIND。\n")
    for activity in activities:
        print(format_row(activity))
        print()

    remind = [a for a in activities if a.status == "REMIND"]
    expired = [a for a in activities if a.status == "EXPIRED"]
    print(f"汇总：{len(activities)} 个活动，{len(remind)} 个待提醒，{len(expired)} 个已截止。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
