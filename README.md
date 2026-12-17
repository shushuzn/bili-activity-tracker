# Bilibili 公开活动信息提醒工具

## 网页入口

**在线看板：https://shushuzn.github.io/bili-activity-tracker/**

看板收录 B 站官方「有奖活动」页面及活动列表中的当前进行中活动（约 220 个），支持状态筛选（即将截止 / 进行中 / 长期活动）、领域筛选、关键词搜索、优先级/奖励信息/截止时间排序（已核对奖励优先）、分批加载、倒计时提醒、本地“我的计划”收藏、筛选链接分享，以及一键导出 `.ics` 截止日历。奖励线索仅根据官方接口返回的名称、标签和备注做关键词扫描，未逐个核对活动页正文，具体奖励规则以活动页为准。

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

看板只对台账中填写完整且带核对日期的活动显示“已核对奖励”和奖励摘要；其余活动如果命中关键词，只显示“奖金线索 / 流量线索 / 周边线索”，不代表实际规则。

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
