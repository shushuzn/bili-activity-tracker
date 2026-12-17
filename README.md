# Bilibili 公开活动信息提醒工具

## 网页入口

**在线看板：https://shushuzn.github.io/bili-activity-tracker/**

看板收录 B 站官方「有奖活动」页面及活动列表中的当前进行中活动（约 220 个），支持状态筛选（即将截止 / 进行中 / 长期活动）、领域筛选、关键词搜索、优先级/奖励信息/截止时间排序（已核对奖励优先）、分批加载、倒计时提醒、本地“我的计划”收藏、筛选链接分享，以及一键导出 `.ics` 截止日历。已对全部活动页建立奖励核对台账：能提取文字/结构化奖池的显示具体奖励摘要；页面只有占位金额、图片或动态规则的标记为“已检查活动页”并说明未提取到可量化奖励，具体规则以活动页为准。

## 定位

仅用于**公开活动信息整理、去重、优先级排序和截止提醒**。工具不会自动报名、自动投稿、自动点赞/投币/评论、自动抽奖或领取奖励；所有参与动作必须由本人在 B 站官方客户端或网页完成。

## 目录

```text
bili-activity-tracker/
├── index.html              # GitHub Pages 看板（内联活动数据）
├── data/activities.json    # 活动数据 JSON 备份
├── refresh_activities.py   # 从 B 站官方公开活动列表刷新数据
├── README.md
├── activities.example.csv
├── activities.csv
└── track_activities.py
```

## 使用

### 自动刷新官方活动

```bash
python3 refresh_activities.py
```

脚本读取两个官方公开接口：主数据源为「有奖活动」`activity_components/video_activity/hot_activity`，补充数据源为「活动列表」`x/activity/page/list`；随后进行去重、分类、按截止时间计算优先级，并同步更新 `activities.csv`、`data/activities.json` 和 `index.html`。

仓库已配置 `.github/workflows/refresh.yml`：每天北京时间 00:30 自动刷新并提交数据，也可在 GitHub Actions 页面手动触发 `workflow_dispatch`。

### 人工核对奖励台账

奖励信息不依赖自动识别，按人工阅读活动页后的结果维护在 `reward_overrides.json`（按活动 URL 索引）。每条记录包含 `name`、`reward_type`、`reward_summary`、`verified_at`。

```bash
python3 reward_tools.py pending --limit 20   # 列出尚未人工核对的活动
python3 reward_tools.py check                # 校验台账格式与活动匹配
python3 reward_tools.py sync                 # 同步到 CSV / JSON / index.html（不访问网络）
```

看板对台账中填写完整且带核对日期的活动显示奖励摘要：有具体奖励的标记为“已核对奖励”，`reward_type=unknown` 的标记为“已检查活动页”（页面仅有占位金额、图片或动态规则）；尚未录入台账的活动才会退回关键词“奖金线索 / 流量线索 / 周边线索”。当前 220 条活动均已检查，其中 102 条提取到具体奖励线索，118 条为无可量化文字奖励的占位/图片规则页面。

### AIGC 活动筛选

`aigc_overrides.json` 按活动 URL 记录人工归类的 AIGC 活动：`role=core` 为核心 AIGC 创作活动，`role=track` 为综合活动中的 AIGC 赛道/奖项。当前共 17 个有效活动（12 个核心 + 5 个含 AIGC 赛道），看板工具栏的「AIGC 活动」按钮可一键筛选，也可用 `?aigc=1` 分享筛选链接。刷新数据时会自动合并该文件；已排除「大众AI智行大赛」（智能辅助驾驶）和「AI无限竞技场」（AI 模型测评榜）等非 AIGC 创作主题。

### 本地终端提醒

```bash
python3 track_activities.py
```

终端会输出：剩余天数、截止时间、优先级、提醒状态；到期前 7 天内标记为 `REMIND`。

## 合规边界

- 只采集公开页面中已可见的活动名称、链接、截止时间和参与条件。
- 不使用账号 Cookie、登录态、风控绕过、接口签名破解或批量脚本。
- 不做多账号、刷互动、刷播放、刷赞、自动抽奖或自动领奖。
- 若活动规则与本工具说明冲突，以 B 站官方规则为准。

## 后续可选扩展

- 增加官方公告页 RSS 或公开页面链接配置。
- 按领域、奖金量级、剩余时间、内容垂直度排序。
- 生成 Markdown 周报，辅助筛选值得参与的征稿活动。
