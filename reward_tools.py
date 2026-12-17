#!/usr/bin/env python3
"""人工奖励台账工具（不访问网络）。

用法：
  python3 reward_tools.py pending --limit 30   # 列出尚未人工核对的活动
  python3 reward_tools.py check                # 校验 reward_overrides.json
  python3 reward_tools.py sync                 # 把台账应用到本地 CSV / JSON / index.html
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import refresh_activities as ra

BASE_DIR = Path(__file__).resolve().parent
JSON_PATH = BASE_DIR / "data" / "activities.json"


def load_activities() -> list[dict]:
    return json.loads(JSON_PATH.read_text(encoding="utf-8"))


def cmd_pending(limit: int) -> int:
    overrides = ra.load_reward_overrides()
    rows = load_activities()
    pending = [r for r in rows if r.get("url") not in overrides]
    order = {"3": 0, "2": 1, "1": 2}
    pending.sort(key=lambda r: (order.get(str(r.get("priority")), 9), r.get("end_date", ""), r.get("name", "")))
    print(f"共 {len(rows)} 个活动，已核对 {len(rows) - len(pending)} 个，待核对 {len(pending)} 个。\n")
    for row in pending[:limit]:
        print(f"[{row.get('priority', '-')}] {row.get('end_date', '')} | {row.get('category', '')} | {row.get('name', '')}")
        print(f"    {row.get('url', '')}")
    if len(pending) > limit:
        print(f"\n其余 {len(pending) - limit} 个待核对活动已省略，可用 --limit 调整。")
    return 0


def cmd_check() -> int:
    overrides = ra.load_reward_overrides()
    rows = load_activities()
    known_urls = {r.get("url", "") for r in rows}
    errors: list[str] = []
    for url, item in overrides.items():
        if not isinstance(item, dict):
            errors.append(f"{url}: 条目不是对象")
            continue
        if url not in known_urls:
            errors.append(f"{url}: 当前活动数据中不存在该 URL")
        name = str(item.get("name") or "").strip()
        summary = str(item.get("reward_summary") or "").strip()
        verified = str(item.get("verified_at") or "").strip()
        rtype = str(item.get("reward_type") or "").strip()
        if not name:
            errors.append(f"{url}: 缺少 name")
        if not summary:
            errors.append(f"{url}: 缺少 reward_summary")
        if not verified:
            errors.append(f"{url}: 缺少 verified_at")
        if rtype not in ra.REWARD_TYPES:
            errors.append(f"{url}: reward_type 必须是 {sorted(ra.REWARD_TYPES)} 之一")
    if errors:
        print("台账校验失败：")
        for err in errors:
            print(" -", err)
        return 1
    matched = sum(1 for r in rows if r.get("url") in overrides)
    print(f"台账校验通过：{len(overrides)} 个条目，匹配当前活动 {matched} 个。")
    return 0


def cmd_sync() -> int:
    rows = load_activities()
    overrides = ra.load_reward_overrides()
    for row in rows:
        ra.apply_reward(row, overrides)
    today = datetime.now(ra.CST).strftime("%Y-%m-%d")
    ra.write_outputs(rows, today)
    verified = sum(1 for r in rows if r.get("reward_verified_at") and r.get("reward_summary"))
    print(f"已把 {verified} 条人工核对奖励同步到 activities.csv、data/activities.json 和 index.html。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="人工奖励台账工具")
    sub = parser.add_subparsers(dest="command", required=True)
    p_pending = sub.add_parser("pending", help="列出待人工核对的活动")
    p_pending.add_argument("--limit", type=int, default=30)
    sub.add_parser("check", help="校验 reward_overrides.json")
    sub.add_parser("sync", help="把台账同步到本地输出文件")
    args = parser.parse_args()
    if args.command == "pending":
        return cmd_pending(max(1, args.limit))
    if args.command == "check":
        return cmd_check()
    if args.command == "sync":
        return cmd_sync()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())