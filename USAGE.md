# 📖 study_trace 使用说明书

> v0.3.0 · 嵌入式 Linux 网络层开发学习追踪系统  
> 配套学习计划：`C:\.a\学习计划v7\`  
> 数据存储：`data/`

---

## 目录

1. [这是什么](#1-这是什么)
2. [快速开始](#2-快速开始)
3. [日常使用流程](#3-日常使用流程)
4. [每日问卷填写](#4-每日问卷填写)
5. [命令速查](#5-命令速查)
6. [三条铁律](#6-三条铁律)
7. [与学习计划 v7 联动](#7-与学习计划-v7-联动)
8. [数据说明](#8-数据说明)
9. [常见问题](#9-常见问题)

---

## 1. 这是什么

study_trace 是一个**学习日志追踪系统**，帮你：

- ✅ 每天记录学了什么、学了多久、状态如何
- ✅ 自动统计周/月度数据，发现学习模式
- ✅ 追踪卡点和薄弱环节
- ✅ 与学习计划 v7 联动，查看并在明确操作后更新阶段进度
- ✅ 生成周报，保留学习证据

整套系统帮你回答三个问题：
1. **我学了什么？** → 每日记录
2. **我学得怎么样？** → 分析报告
3. **下一步学什么？** → 与计划联动

---

## 2. 快速开始

### 环境要求

- Python 3.10+
- 无需安装额外依赖（只使用标准库）

### 启动方式

```powershell
Set-Location C:\.a\study_trace
.\windows-setup.cmd
python -m study_trace
```

默认地址为 `http://127.0.0.1:5280`。Web 直接调用 application services，不通过 CLI 子进程；数据仍只保存在本机。
配置和凭据只允许本地修改，Web 不提供编辑或回显。`windows-stop.cmd` 不会停止或清空学习计时器。


### 第一次使用

```bash
# 1. 查看当前状态
python -m study_trace status

# 2. 查看学习计划进度
python -m study_trace plan

# 3. 生成周报
python -m study_trace report
```

---

## 3. 日常使用流程

### 每天晚上（推荐 22:00~23:00）

```
① 启动问卷：python run.py，或启动对话：python -m study_trace checkin
② 填写/回答今日学习内容
③ 查看分析反馈（AI 会自动回复）
④ 确认明天的 Must
```

### 对话式录入

不想每天填写整张表时，运行：

```bash
python -m study_trace checkin
```

它默认询问学习/休息、记录日期、实际内容、实际时长、卡点和可验证结果；记录日期是今天且有 `study-assistant` 今日计时时，才会询问两套时间是否重叠。加上 `--details` 可继续逐项记录状态、类别、睡眠等可选字段。未回答的可选项会保持未记录，程序不会按计划、历史记录或自动计时补猜；必填项留空不会被当成“未记录”。

最后会展示一份草稿。只有输入 `确认保存` 才写入 `data/study_log.json`；任意其他输入都会取消保存。对话式保存不会同步外部 `STATUS.md`。GUI 问卷和 `log` 命令仍可继续使用。

对接聊天 agent 时，可以让它读取问题结构并按顺序提问：

```bash
python -m study_trace checkin --questions --type study --record-date 2026-07-21 --assistant-hours 1.5
```

### 每周日/周一

```
① 查看周报：python -m study_trace report
② 看周报文件：logs/学习周报_*.md
③ 做周复盘
```

### 每月初

```
① 查看月度数据：python -m study_trace monthly
② 回顾趋势：python -m study_trace trends
③ 规划下月重点
```

---

## 4. 每日问卷填写

启动 `python run.py` 后会弹出 GUI 问卷，填写以下字段：

| 字段 | 说明 | 示例 |
|------|------|------|
| **日期** | 默认今天 | 2026-07-17 |
| **学习类型** | study / rest | study |
| **时长(小时)** | 学了多久。如果 study-assistant 已有计时，问卷会自动预填并标记来源，提交时会弹出确认提醒 | 1.0 |
| **时段(块)** | 勾选用了几块时间 | [6] |
| **v7 任务引用** | 可选，用于把实际记录对应到计划任务 | phase1-week1 |
| **预估用时(分钟)** | 可选，填写计划对该任务的预计时长 | 90 |
| **Must 结果** | 可选，显式填写 done/partial/deferred/blocked | done |
| **偏差原因** | 可选，解释实际与预估不一致的原因 | 调试耗时超出预期 |
| **内容** | 今天学了什么 | 单进程TCP echo |
| **类别** | 理论/编码/刷题/复习/项目/面试准备 | 编码 |
| **卡点** | 卡住的问题（无则填"无"） | 无 |
| **明天起点** | 明天从哪里开始 | 多进程echo |
| **状态** | 流畅/一般/吃力/不想学 | 流畅 |
| **掌握度** | 1~5 自评 | 4 |
| **材料类型** | 教材/文档/视频/项目实战 | 项目实战 |
| **学习动作** | 跟敲/调试/复习/笔记 | 复习回顾 |
| **前晚睡眠** | 前晚睡了几个小时。不足 7h 提交时会弹窗提醒 | 8.0 |
| **备注** | 任何想记录的 | — |

### 时段块（blocks）说明

```
块1: 07:15~08:45    块2: 09:00~10:30
块3: 10:45~12:15    块4: 14:10~15:40
块5: 19:00~20:30    块6: 20:40~22:10
块7: 22:20~23:50
```

如果作息时间不同，可以编辑 `study_trace/storage.py` 中的 `BLOCK_NAMES` 字典自定义时间。
最大块编号 `MAX_BLOCK=12`，允许分配块 1~12。

### 时间重叠提醒

如果 study-assistant 已有今日学习时长，GUI 会预填时长字段（可修改）。
提交时如果时长来自预填且 study-assistant 有时间记录，会弹窗提醒确认两套时间不重叠。

### 块-时一致性校验

如果勾选的 blocks 数与填写时长偏差超过 1 小时（例如勾了 3 块约 4.5h 却填了 2h），提交时会弹窗提醒确认。

### 预计时间校准

`estimate_minutes` 是任务预估，实际时间继续使用已有的 `duration_hours`（分析时换算为分钟，不重复存储 `actual_minutes`）。运行 `summary`、`weekly` 或 `trends` 时，可在 `estimate_calibration` 中查看：

- `estimated_records`：有正数预估的学习记录数；
- `actual_estimate_ratio`：实际分钟总和 / 预估分钟总和，`1.0` 约等于估时准确，>1 表示低估；
- `median_variance_ratio`：逐条 `(实际-预计)/预计` 的中位数。

没有实际时长的记录会计入 `estimated_records`，但不会计入比例样本。

### 任务模式与支持层级

学习记录可选填写：

- `task_mode`：`稳固` 或 `挑战`；
- `support_level`：`独立`、`查文档` 或 `与 AI 协作`。

GUI 的学习记录表单和 `checkin --questions` 都会提供这些选项。直接命令行记录可使用：

```powershell
python -m study_trace log --content "堆越界调试" --hours 1.5 --task-mode 挑战 --support-level 独立
```

`summary`、`weekly`、`monthly` 和 `trends` 会在有明确记录时输出 `task_mode_distribution` 与 `support_level_distribution`；历史记录缺失时保持未记录，不会自动补值。

### 睡眠不足与周日约束

提交学习记录时系统会自动检查：

- **睡眠不足**：如果 `sleep_hours < 7`，弹出警告并建议自行降为保链日（1 块）
- **周日学习**：周日提交 type=study 时提醒铁律要求全天休息

两者均为提醒，不强制阻止提交，尊重你的自主判断。

### STATUS.md 日志（进阶用法）

项目不会在仓库内创建 `STATUS.md`；GUI 会尝试同步外部 `STATUS.md`，其中可维护每日的：

- **Must**：今天必须完成的一件事
- **Should**：应该做的事
- **Could**：有余力做的事
- **Done**：实际完成了什么
- **Green**：什么跑通了/学会了
- **Blocked**：被什么卡住了
- **Next**：下一步最小动作

你可以在问卷中直接填写这些字段。外部文件路径优先使用 `STATUS_MD_PATH`，未设置时使用 `C:/.a/学习计划v7/STATUS.md`；文件不可用不会影响主记录保存。

写入采用**合并模式**：读取已有内容后只更新指定字段，保留手动编辑的部分，不会覆盖。

---

## 5. 命令速查

所有命令在 `C:\.a\study_trace` 目录下执行。

### 核心命令

| 命令 | 作用 | 用法 |
|------|------|------|
| `status` | 当前状态快照 | `python -m study_trace status` |
| `weekly` | 本周 vs 上周对比 | `python -m study_trace weekly` |
| `monthly` | 本月 vs 上月对比 | `python -m study_trace monthly` |
| `trends` | 过去4周趋势 | `python -m study_trace trends` |
| `summary` | 全量摘要 | `python -m study_trace summary` |
| `report` | 生成周报 Markdown（统计过去 7 天，文件名带时间戳） | `python -m study_trace report` |
| `syllabus` | study-assistant 知识点树 | `python -m study_trace syllabus` |
| `plan` | 学习计划 v7 进度 | `python -m study_trace plan` |
| `plan-export` | 导出计划为 Markdown 概览 | `python -m study_trace plan-export` |
| `export` | 导出 CSV | `python -m study_trace export --format csv` |
| `log` | CLI 快捷记录（不开 GUI） | `python -m study_trace log --content "..." --hours 2` |

### 带参数的命令

```bash
# 生成周报（统计过去 7 天数据）
python -m study_trace report

# CLI 快捷记录（不开 GUI）
python -m study_trace log --content "多进程 TCP echo" --hours 2 --status 流畅
python -m study_trace log -c "epoll 笔记" -t 1.5 -s 一般 --category "理论 | 编码"

# 导出计划为 Markdown 概览
python -m study_trace plan-export
python -m study_trace plan-export -o docs/plan.md

# GUI 问卷
python run.py
```

### 输出说明

- `status`/`weekly`/`monthly`/`trends`：输出 JSON（可在终端查看，也可被 AI 读取）
- `status` 中 `total_records` 表示原始记录条目数，`unique_study_days` 表示去重后的学习天数；同一天多条记录不会被悄悄合并
- `report`：输出 Markdown（统计过去 7 天，同时保存到 `logs/` 目录）
- `report` 可根据学习内容推断缺失的类别、材料类型和学习动作；推断只显示在报告中并标注“推断”，不会回写或修改学习记录
- `syllabus`/`plan`：输出格式化文本
- `plan-export`：输出 Markdown 概览（支持 `-o 文件路径` 写入文件）
- `export`：不带 `-o` 时输出 CSV 到终端，带 `-o` 时写入 UTF-8 CSV 文件

### CLI 快捷记录

不想开 GUI 时，可以直接用命令行记录：

```bash
# 最简用法
python -m study_trace log --content "学习内容" --hours 2

# 完整参数
python -m study_trace log -c "TCP echo 调试" -t 2.5 -s 流畅 --category "编码 | 项目" --stuck "无"
```

参数说明：

| 参数 | 缩写 | 说明 |
|------|------|------|
| `--content` | `-c` | 学习内容 |
| `--hours` | `-t` | 学习时长（小时） |
| `--blocks` | `-b` | 学习块编号（如 1 2 3） |
| `--status` | `-s` | 学习状态（流畅/一般/吃力/不想学，默认一般） |
| `--mastery` | — | 自评掌握度 1-5 |
| `--sleep` | — | 前晚睡眠时长（小时） |
| `--category` | — | 类别（如 "编码 | 项目"） |
| `--material` | — | 学习材料类型（逗号分隔） |
| `--action` | — | 学习动作（逗号分隔，如 "阅读,调试/排查"） |
| `--stuck` | — | 卡点描述（默认 "无"） |
| `--v7-task-ref` | — | 学习计划 v7 任务引用（不替代 `plan_id`） |
| `--estimate` / `--estimate-minutes` | — | 预估用时（分钟） |
| `--must-status` | — | Must 结果：done/partial/deferred/blocked |
| `--variance-reason` | — | 实际与预估偏差原因 |
| `--status-done` | — | 今日完成内容 |
| `--status-green` | — | 可运行证据 |
| `--status-blocked` | — | 今日阻塞 |
| `--status-next` | — | 下一步起点 |
| `--status-must` | — | 明日必须 |
| `--status-should` | — | 明日应该 |
| `--status-could` | — | 明日可选 |
| `--notes` | — | 备注 |

---

## 6. 三条铁律

> 这套系统的三条底线规则，任何时候不能违反：

1. **🛌 睡眠 ≥ 7 小时**
   - 前一晚睡不够7h → 第二天自动降为"保链日"（1块）
   - 不靠熬夜补进度

2. **🎯 周日全天休息**
   - 周日不安排技术学习
   - 可安排不超过 2 小时的娱乐
   - 中断后的恢复通过"微重启"（20~30分钟）而非"加倍补"

3. **⏱️ 卡住 30 分钟就跳过**
   - 一个知识点/问题卡了 30 分钟还没头绪 → 跳过，记下来
   - 不"死磕"，明天换角度再来

---

## 7. 与学习计划 v7 联动

学习计划 v7（`C:\.a\学习计划v7\`）的结构化进度由 `data/plan_v7.json` 保存，`plan` 命令负责读取和展示；学习记录不会自动推进 checklist 或阶段。

### 当前状态

```bash
python -m study_trace plan
```

输出示例：
```
━━━ 📋 学习计划 v7 ━━━
阶段 1：Linux/C 工程与调试
进度：0%  |  状态：🔄 in_progress
总体：1/8 阶段完成（12%）
第 1 周 · 本周目标：8~12 块
Checklist：0/6
```

### 导出为 Markdown

plan_v7.json 是计划的主数据源。可以导出为可读的 Markdown 概览：

```bash
# 输出到终端
python -m study_trace plan-export

# 写入文件
python -m study_trace plan-export -o docs/计划概览.md
```

### 阶段推进规则

| 操作 | 说明 |
|------|------|
| AI 手动判定后推进 | AI 分析 exit_criteria 满足后调用 `complete_phase()` 推进 |
| 手动推进 | `python -c "from study_trace.plan_progress import complete_phase; complete_phase(1)"` |
| 更新 checklist | `python -c "from study_trace.plan_progress import update_checklist; update_checklist(1, 0, True)"` |

### 学习负荷对应

```
保链日 → 1 块（90分钟） — 晚睡/生病/刚恢复时用
标准日 → 3 块（270分钟） — 默认目标
强化日 → 4 块（360分钟） — 状态好时
5块日  → 5 块（450分钟） — 每周最多1~2次
```

启动期第1周目标：**8~12 块/周**

---

## 8. 数据说明

### 文件结构

```
study_trace/
├── data/
│   ├── study_log.json      ← 学习记录（主数据）
│   ├── study_log.json.bak  ← 自动备份
│   ├── summary.json        ← 自动生成的摘要快照
│   └── plan_v7.json        ← 学习计划 v7 结构化数据
├── logs/
│   └── 学习周报_*.md       ← 生成的周报
├── study_trace/
│   ├── analyze.py          ← 分析引擎
│   ├── storage.py          ← 数据持久化
│   ├── syllabus.py         ← study-assistant 联动
│   ├── status_md.py        ← STATUS.md 读写
│   ├── profile.py          ← 用户画像系统
│   ├── plan_progress.py    ← 学习计划 v7 进度管理
│   └── gui.py              ← 问卷 GUI
├── run.py                  ← 问卷启动入口
└── USAGE.md                ← 本说明书
```

`STATUS.md` 是外部联动文件，不位于本仓库。路径优先级为环境变量 `STATUS_MD_PATH`，其次为 `C:/.a/学习计划v7/STATUS.md`。

使用 `STUDY_TRACE_DATA_DIR` 进行隔离运行时不会自动改变该外部路径；若命令会同步 `STATUS.md`，请同时将 `STATUS_MD_PATH` 指向临时文件。

### 数据格式

每条学习记录包含：
```json
{
  "date": "2026-07-17",
  "type": "study",
  "duration_hours": 1.0,
  "blocks": [6],
  "v7_task_ref": "phase1-week1",
  "estimate_minutes": 90,
  "must_status": "done",
  "variance_reason": "",
  "task_mode": "挑战",
  "support_level": "独立",
  "content": "单进程TCP echo",
  "category": "编码",
  "stuck_point": "无",
  "next_start": "多进程echo",
  "status": "流畅",
  "mastery": 4,
  "sleep_hours": 8.0
}
```

---

## 9. 已知限制

- **计划推进自动化**：checklist 完成状态和阶段推进需手动调用 API（或让 AI 判定），不会根据学习内容自动匹配推进
- **query 命令**：暂不支持按日期/类别/状态过滤导出记录，需要可编辑 `data/study_log.json`
- **关键约束非强制**：睡眠不足和周日提醒均为弹窗提示，不阻止提交，自律仍需自己把控

---

## 10. 常见问题

### Q: 问卷没有弹出？

手动启动问卷：
```bash
python run.py
```

### Q: 忘记填写某天的记录了？

可以运行 `python -m study_trace checkin`，在日期问题中给出要补记的 `YYYY-MM-DD`；它会按该日期保存，而不是默认为今天。也可以让 AI 按同一套问题帮你补填。

### Q: 数据会不会丢失？

每次保存都会自动备份到 `study_log.json.bak`。如果数据损坏，可以用备份恢复。

### Q: 换了电脑怎么办？

把整个 `study_trace` 文件夹复制到新电脑，确保 Python 可用即可。

### Q: 怎么修改学习计划 v7 的阶段数据？

编辑 `data/plan_v7.json`，修改对应字段后保存即可。也找 AI 帮你改。

### Q: 怎么和 AI 对话？

直接告诉支持本仓库工具的 AI “帮我记录今天”即可。它应先问学习/休息、实际内容、时长、卡点和必要的时间重叠关系，再展示草稿；你明确说“确认保存”后才可以写入。

AI 不应把计划、上一条记录、模糊匹配结果或自己的推测当成你的回答，也不应因为一次对话自动完成知识点或 v7 checklist。没有接入聊天 agent 时，`python -m study_trace checkin` 提供同样的逐题流程。
