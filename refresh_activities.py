#!/usr/bin/env python3
"""从 B 站官方公开活动列表刷新本看板的活动数据。

仅请求公开的 activity/page/list 接口，不使用账号登录态、Cookie，
不执行任何报名、投稿、互动、抽奖或领奖动作。
"""
from __future__ import annotations

import csv
import json
import re
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "activities.csv"
JSON_PATH = BASE_DIR / "data" / "activities.json"
INDEX_PATH = BASE_DIR / "index.html"

CST = timezone(timedelta(hours=8))
API = "https://api.bilibili.com/x/activity/page/list?plat=1,3&mold=0&http=3&pn={pn}&ps=20"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/blackboard/activity-list.html",
}
FIELDS = ["name", "category", "end_date", "url", "eligibility", "priority", "notes"]

# 人工核对过、但不在网页版活动中心的补充活动
CURATED_EXTRAS = [
    {
        "name": "王者荣耀12月UP主激励计划",
        "category": "游戏",
        "end_date": "2026-12-28",
        "url": "https://link.bilibili.com/p/eden/news?mid=481955831#/newsdetail?id=5243",
        "eligibility": "首次公开原创视频；≥15秒；选择 #王者荣耀UP主激励计划 话题并加【王者荣耀】标签",
        "priority": "3",
        "notes": "瓜分赛道可叠加；定向赛道每人仅取最高奖；已领其他活动奖励或商单稿件不参与评选",
    },
    {
        "name": "CS2赛事三重奏征稿",
        "category": "游戏",
        "end_date": "2026-12-31",
        "url": "https://link.bilibili.com/p/eden/news?native.theme=1&native_theme=1#/newsdetail?id=5216",
        "eligibility": "首次公开原创CS/CS2主题视频；≥15秒；投稿时关联 #CS2# 或 #CS：GO# 及对应赛事话题",
        "priority": "3",
        "notes": "奖池含爆款瓜分、持续更新、新人创作、赛事主题、明星选手、系列栏目、AI剧场；商单稿件不参与结算",
    },
    {
        "name": "新年晚会哔看企划-跨年篇",
        "category": "娱乐",
        "end_date": "2027-01-15",
        "url": "https://www.bilibili.com/opus/1281674217491791878",
        "eligibility": "2026-2027各地跨年晚会主题二创；投稿至娱乐区；≥30秒；添加 #新年晚会哔看企划 话题",
        "priority": "2",
        "notes": "单项奖 TOP1 1000元、TOP2 800元、TOP3 600元、TOP4-5 300元；宝藏安利奖需播放量≥1万并瓜分2000元",
    },
]

# 已人工核对过的活动：用更准确的规则描述覆盖接口摘要
OVERRIDES = {
    2804: {
        "eligibility": "首次公开原创视频；≥15秒；选择 #我在王者搞科研 话题并加【王者荣耀】标签",
        "notes": "定向创作赛道；评选最低播放量需达标1万；数据统计至2027-01-15 23:59",
        "priority": "2",
    }
}


def fetch_page(pn: int) -> dict:
    req = urllib.request.Request(API.format(pn=pn), headers=HEADERS)
    last_err = None
    for _ in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.load(resp)
            if data.get("code") == 0:
                return data.get("data") or {}
            last_err = RuntimeError(f"API code={data.get('code')} {data.get('message')}")
        except Exception as exc:  # network hiccup: retry once
            last_err = exc
        time.sleep(0.4)
    raise RuntimeError(f"fetch page {pn} failed: {last_err}")


def fetch_all() -> list[dict]:
    first = fetch_page(1)
    total = int(first.get("total") or 0)
    items = list(first.get("list") or [])
    size = len(items) or 20
    pages = (total + size - 1) // size
    if pages > 1:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(fetch_page, range(2, pages + 1)))
        for data in results:
            items.extend(data.get("list") or [])
    return items


def classify(name: str) -> str:
    if any(k in name for k in ["Bonly", "bilibilionly", "同人会", "同人创作"]):
        return "同人"
    if any(k in name for k in ["动画", "小剧场", "寻光计划", "胶囊计划"]):
        return "动画"
    if any(k in name for k in ["好片", "电影", "影视"]):
        return "影视"
    if any(k in name for k in ["Live", "音乐", "歌"]):
        return "音乐"
    if any(k in name for k in ["画师", "画"]):
        return "绘画"
    if any(k in name for k in ["HYROX", "薄肌", "健身", "运动"]):
        return "生活"
    if any(k in name for k in ["AI", "航展", "智行", "汽车", "科技"]):
        return "科技"
    if any(k in name for k in ["王者", "第五人格", "蛋仔", "鸣潮", "明日方舟", "洛克王国", "碧蓝航线", "暖暖",
                                "少女前线", "白银之城", "星布谷地", "山海奇旅", "命运扳机", "异人之下",
                                "弧光猎人", "CS", "闪耀吧", "三谋", "物华弥新", "阴阳师", "游戏", "IVL", "赛事"]):
        return "游戏"
    return "综合"


def infer_eligibility(name: str, desc: str, category: str) -> str:
    text = f"{name} {desc}"
    if any(k in text for k in ["投稿", "激励", "创作", "大赛", "种草", "同人", "Bonly", "only", "征集"]):
        return "按官方活动页要求投稿原创作品，具体话题、分区与奖励规则以页面为准"
    if "直播" in text:
        return "按官方活动页参与直播或投稿，规则以页面为准"
    if any(k in text for k in ["IVL", "赛事"]):
        return "按官方活动页参与赛事相关活动，规则以页面为准"
    if "画师" in text:
        return "按官方活动页完成画师认证报名，要求以页面为准"
    return "按官方活动页规则参与，具体条件与奖励以页面为准"


def build() -> list[dict]:
    now = datetime.now(CST)
    today = now.date()
    raw = fetch_all()
    active = []
    for x in raw:
        try:
            stime = int(x.get("stime") or 0)
            etime = int(x.get("etime") or 0)
        except (TypeError, ValueError):
            continue
        if stime <= now.timestamp() <= etime and x.get("state") == 1:
            active.append(x)

    # 同名重复入口去重：优先保留有 desc、截止更晚的条目
    dedup: dict[str, dict] = {}
    for x in active:
        key = (x.get("name") or "").strip()
        old = dedup.get(key)
        if old is None:
            dedup[key] = x
        else:
            score_new = (bool(x.get("desc")), int(x.get("etime") or 0))
            score_old = (bool(old.get("desc")), int(old.get("etime") or 0))
            if score_new > score_old:
                # 保留原有 desc（若有）
                if not x.get("desc") and old.get("desc"):
                    x["desc"] = old["desc"]
                dedup[key] = x
            elif not old.get("desc") and x.get("desc"):
                old["desc"] = x["desc"]

    rows: list[dict] = []
    for x in dedup.values():
        name = (x.get("name") or "").strip()
        if not name:
            continue
        end_dt = datetime.fromtimestamp(int(x["etime"]), CST)
        end_date = end_dt.strftime("%Y-%m-%d")
        category = classify(name)
        desc = (x.get("desc") or "").strip()
        url = (x.get("pc_url") or x.get("h5_url") or "").strip()
        if url.startswith("//"):
            url = "https:" + url
        elif url.startswith("http://"):
            url = "https://" + url[len("http://"):]
        if not url:
            continue
        days_left = (end_dt.date() - today).days
        long_term = end_dt.year >= 2029
        if long_term:
            priority = "1"
        elif days_left <= 14:
            priority = "3"
        elif days_left <= 45:
            priority = "2"
        else:
            priority = "1"
        notes = desc or "官方活动列表收录的进行中活动，规则与奖励以活动页为准"
        if long_term:
            notes += "；长期活动页，截止日期可能为占位值"
        row = {
            "name": name,
            "category": category,
            "end_date": end_date,
            "url": url,
            "eligibility": infer_eligibility(name, desc, category),
            "priority": priority,
            "notes": notes,
        }
        if x.get("id") in OVERRIDES:
            row.update(OVERRIDES[x["id"]])
        rows.append(row)

    names = {r["name"] for r in rows}
    for extra in CURATED_EXTRAS:
        if extra["name"] not in names:
            rows.append(dict(extra))

    order = {"3": 0, "2": 1, "1": 2}
    rows.sort(key=lambda r: (order.get(str(r["priority"]), 9), r["end_date"], r["name"]))
    return rows


def write_outputs(rows: list[dict], today: str) -> None:
    with CSV_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    JSON_PATH.parent.mkdir(exist_ok=True)
    JSON_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    html = INDEX_PATH.read_text(encoding="utf-8")
    lines = ["    const activities = ["]
    for i, row in enumerate(rows):
        comma = "," if i < len(rows) - 1 else ""
        lines.append("      " + json.dumps(row, ensure_ascii=False, separators=(",", ":")) + comma)
    lines.append("    ];")
    block = "\n".join(lines)
    html, n = re.subn(r"    const activities = \[[\s\S]*?\n    \];", block, html, count=1)
    if n != 1:
        raise RuntimeError("failed to replace activities block in index.html")
    html = re.sub(r"最近核对 \d{4}-\d{2}-\d{2}", f"最近核对 {today}", html)
    INDEX_PATH.write_text(html, encoding="utf-8")


def main() -> int:
    now = datetime.now(CST)
    rows = build()
    write_outputs(rows, now.strftime("%Y-%m-%d"))
    from collections import Counter
    cats = Counter(r["category"] for r in rows)
    print(f"已更新 {len(rows)} 个进行中活动（{now.strftime('%Y-%m-%d %H:%M')}）")
    print("分类：" + " / ".join(f"{k} {v}" for k, v in cats.most_common()))
    for r in rows:
        print(f"[{r['priority']}] {r['end_date']} {r['category']} | {r['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())