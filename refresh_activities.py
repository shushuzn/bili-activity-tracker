#!/usr/bin/env python3
"""从 B 站官方公开接口刷新本看板的活动数据。

数据源：
1. 官方「有奖活动」列表：activity_components/video_activity/hot_activity
2. 官方「活动列表」：x/activity/page/list

仅请求公开接口，不使用账号登录态、Cookie，不执行任何报名、投稿、互动、抽奖或领奖动作。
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
REWARDS_PATH = BASE_DIR / "reward_overrides.json"
AIGC_PATH = BASE_DIR / "aigc_overrides.json"

CST = timezone(timedelta(hours=8))
HOT_API = "https://api.bilibili.com/x/activity_components/video_activity/hot_activity?ps=20&pn={pn}"
PAGE_API = "https://api.bilibili.com/x/activity/page/list?plat=1,3&mold=0&http=3&pn={pn}&ps=20"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/blackboard/era/reward-activity-list-page.html",
}
FIELDS = ["name", "category", "end_date", "url", "eligibility", "priority", "notes", "reward_type", "reward_summary", "reward_verified_at", "aigc_role", "aigc_note"]
REWARD_TYPES = {"cash", "mixed", "goods", "flow", "other", "unknown"}

# 已人工核对过的活动：用更准确的规则描述覆盖接口摘要
OVERRIDES = {
    2804: {
        "eligibility": "首次公开原创视频；≥15秒；选择 #我在王者搞科研 话题并加【王者荣耀】标签",
        "notes": "定向创作赛道；评选最低播放量需达标1万；数据统计至2027-01-15 23:59",
        "priority": "2",
    }
}

CATEGORY_BY_LABEL = {
    "游戏": "游戏",
    "知识": "知识",
    "影视": "影视",
    "音乐": "音乐",
    "动画": "动画",
    "番剧": "动画",
    "国创": "动画",
    "科技数码": "科技",
    "科技": "科技",
    "AI": "科技",
    "人工智能": "科技",
    "汽车": "科技",
    "时尚美妆": "生活",
    "美食": "生活",
    "亲子": "生活",
    "生活": "生活",
    "生活兴趣": "生活",
    "户外": "生活",
    "旅游": "生活",
    "舞蹈": "娱乐",
    "鬼畜": "娱乐",
    "娱乐": "娱乐",
    "综艺": "娱乐",
    "同人": "同人",
    "Bonly": "同人",
    "小剧场": "影视",
    "电影": "影视",
    "电视剧": "影视",
}

GAME_WORDS = [
    "王者", "第五人格", "蛋仔", "鸣潮", "明日方舟", "洛克王国", "碧蓝航线", "暖暖", "少女前线",
    "白银之城", "星布谷地", "山海奇旅", "命运扳机", "异人之下", "弧光猎人", "CS", "闪耀吧",
    "三谋", "物华弥新", "阴阳师", "游戏", "IVL", "赛事", "原神", "异环", "蓝色星原", "伊莫",
    "重返未来", "战双", "雀魂", "火影忍者", "穿越火线", "和平精英", "逆水寒", "魔兽世界", "超自然",
    "遗忘之海", "因缘精灵", "燕云", "永劫无间", "无畏契约", "金铲铲", "英雄联盟", "赛马娘", "崩坏",
]


def fetch_json(url: str, retries: int = 3) -> dict:
    req = urllib.request.Request(url, headers=HEADERS)
    last_err = None
    for _ in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.load(resp)
            if data.get("code") == 0:
                return data.get("data") or {}
            last_err = RuntimeError(f"API code={data.get('code')} {data.get('message')}")
        except Exception as exc:
            last_err = exc
        time.sleep(0.4)
    raise RuntimeError(f"fetch failed {url}: {last_err}")


def fetch_hot() -> list[dict]:
    first = fetch_json(HOT_API.format(pn=1))
    total = int((first.get("page") or {}).get("total") or 0)
    items = list(first.get("list") or [])
    pages = (total + 19) // 20
    if pages > 1:
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda pn: fetch_json(HOT_API.format(pn=pn)), range(2, pages + 1)))
        for data in results:
            items.extend(data.get("list") or [])
    return items


def fetch_page_list() -> list[dict]:
    first = fetch_json(PAGE_API.format(pn=1))
    total = int(first.get("total") or 0)
    items = list(first.get("list") or [])
    size = len(items) or 20
    pages = (total + size - 1) // size
    if pages > 1:
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda pn: fetch_json(PAGE_API.format(pn=pn)), range(2, pages + 1)))
        for data in results:
            items.extend(data.get("list") or [])
    return items


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("http://"):
        return "https://" + url[len("http://"):]
    return url


def norm_name(name: str) -> str:
    return re.sub(r"[\s·：:（）()\-—《》「」【】!！?？/、，,。.\"'“”]", "", name).lower()


def classify(name: str, labels: list[str] | None = None) -> str:
    for label in labels or []:
        if label in CATEGORY_BY_LABEL:
            return CATEGORY_BY_LABEL[label]
    label_text = " ".join(labels or [])
    if any(k in label_text for k in ["Bonly", "同人"]):
        return "同人"
    if any(k in label_text for k in GAME_WORDS + ["王者荣耀", "原神", "无畏契约", "英雄联盟", "金铲铲", "小小英雄", "游戏道具"]):
        return "游戏"
    if any(k in name for k in ["Bonly", "同人"]):
        return "同人"
    if any(k in name for k in ["动画", "小剧场", "寻光计划", "胶囊计划", "番剧"]):
        return "动画"
    if any(k in name for k in ["好片", "电影", "影视"]):
        return "影视"
    if any(k in name for k in ["Live", "音乐", "歌", "翻唱"]):
        return "音乐"
    if any(k in name for k in ["画师", "画"]):
        return "绘画"
    if any(k in name for k in ["HYROX", "薄肌", "健身", "运动"]):
        return "生活"
    if any(k in name for k in ["AI", "航展", "智行", "汽车", "科技"]):
        return "科技"
    if any(k in name for k in GAME_WORDS):
        return "游戏"
    return "综合"


def infer_eligibility(name: str, desc: str) -> str:
    text = f"{name} {desc}"
    if any(k in text for k in ["投稿", "激励", "创作", "大赛", "种草", "同人", "Bonly", "only", "征集", "征稿", "二创"]):
        return "按官方活动页要求投稿原创作品，具体话题、分区与奖励规则以页面为准"
    if "直播" in text:
        return "按官方活动页参与直播或投稿，规则以页面为准"
    if any(k in text for k in ["IVL", "赛事"]):
        return "按官方活动页参与赛事相关活动，规则以页面为准"
    if "画师" in text:
        return "按官方活动页完成画师认证报名，要求以页面为准"
    return "按官方活动页规则参与，具体条件与奖励以页面为准"


def make_row(name: str, url: str, etime: int, labels: list[str] | None, desc: str, now_dt: datetime, api_id: int | None = None) -> dict | None:
    if not name or not url:
        return None
    end_dt = datetime.fromtimestamp(etime, CST)
    days_left = (end_dt.date() - now_dt.date()).days
    long_term = end_dt.year >= 2029
    if long_term:
        priority = "1"
    elif days_left <= 14:
        priority = "3"
    elif days_left <= 45:
        priority = "2"
    else:
        priority = "1"
    label_text = " / ".join((labels or [])[:5])
    notes = desc.strip() if desc else ""
    if label_text:
        notes = (notes + "；" if notes else "") + "官方有奖活动标签：" + label_text
    if not notes:
        notes = "官方活动列表收录的进行中活动，规则与奖励以活动页为准"
    if long_term:
        notes += "；长期活动页，截止日期可能为占位值"
    row = {
        "name": name.strip(),
        "category": classify(name, labels),
        "end_date": end_dt.strftime("%Y-%m-%d"),
        "url": normalize_url(url),
        "eligibility": infer_eligibility(name, desc),
        "priority": priority,
        "notes": notes,
    }
    if api_id in OVERRIDES:
        row.update(OVERRIDES[api_id])
    return row


def build() -> list[dict]:
    now_dt = datetime.now(CST)
    now_ts = now_dt.timestamp()

    rows: list[dict] = []
    names_norm: list[str] = []

    # 主数据源：官方「有奖活动」
    for x in fetch_hot():
        try:
            stime, etime = int(x["stime"]), int(x["etime"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (stime <= now_ts <= etime):
            continue
        row = make_row(x.get("name", ""), x.get("act_url", ""), etime, x.get("hot_labels"), x.get("desc", ""), now_dt)
        if row:
            rows.append(row)
            names_norm.append(norm_name(row["name"]))

    # 补充数据源：官方活动列表，补充有奖活动页未收录的长期或专题活动
    for x in fetch_page_list():
        try:
            stime, etime = int(x.get("stime") or 0), int(x.get("etime") or 0)
        except (TypeError, ValueError):
            continue
        if x.get("state") != 1 or not (stime <= now_ts <= etime):
            continue
        name = (x.get("name") or "").strip()
        nn = norm_name(name)
        if any(nn == existing or (len(nn) >= 6 and (nn in existing or existing in nn)) for existing in names_norm):
            continue
        row = make_row(name, x.get("pc_url") or x.get("h5_url"), etime, x.get("hot_labels"), x.get("desc", ""), now_dt, x.get("id"))
        if row:
            rows.append(row)
            names_norm.append(nn)

    # 同名去重：保留截止更晚的条目
    dedup: dict[str, dict] = {}
    for row in rows:
        key = row["name"]
        old = dedup.get(key)
        if old is None or row["end_date"] > old["end_date"]:
            dedup[key] = row

    order = {"3": 0, "2": 1, "1": 2}
    result = sorted(dedup.values(), key=lambda r: (order.get(str(r["priority"]), 9), r["end_date"], r["name"]))
    overrides = load_reward_overrides()
    for row in result:
        apply_reward(row, overrides)
    return result


def load_aigc_overrides() -> dict:
    """读取人工归类的 AIGC 活动标签（按活动 URL 索引）。"""
    if not AIGC_PATH.exists():
        return {}
    data = json.loads(AIGC_PATH.read_text(encoding="utf-8"))
    items = data.get("items") if isinstance(data, dict) and "items" in data else data
    return items if isinstance(items, dict) else {}


def apply_aigc(row: dict, overrides: dict) -> dict:
    item = overrides.get(row.get("url", "")) or {}
    role = str(item.get("role") or "").strip()
    row["aigc_role"] = role if role in {"core", "track"} else ""
    row["aigc_note"] = str(item.get("note") or "").strip() if row["aigc_role"] else ""
    return row


def load_reward_overrides() -> dict:
    """读取人工核对的奖励台账（按活动 URL 索引）。"""
    if not REWARDS_PATH.exists():
        return {}
    data = json.loads(REWARDS_PATH.read_text(encoding="utf-8"))
    items = data.get("items") if isinstance(data, dict) and "items" in data else data
    return items if isinstance(items, dict) else {}


def apply_reward(row: dict, overrides: dict) -> dict:
    item = overrides.get(row.get("url", "")) or {}
    summary = str(item.get("reward_summary") or "").strip()
    verified = str(item.get("verified_at") or "").strip()
    rtype = str(item.get("reward_type") or "").strip()
    if summary and verified:
        row["reward_type"] = rtype if rtype in REWARD_TYPES else "other"
        row["reward_summary"] = summary
        row["reward_verified_at"] = verified
    else:
        row["reward_type"] = ""
        row["reward_summary"] = ""
        row["reward_verified_at"] = ""
    return row


def write_outputs(rows: list[dict], today: str) -> None:
    aigc_overrides = load_aigc_overrides()
    for row in rows:
        apply_aigc(row, aigc_overrides)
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())