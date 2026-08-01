# study_trace — 学习行为跟踪系统

> **版本** 0.3.0 · 面向嵌入式 Linux 用户态网络软件开发的每日学习追踪工具
>
> 配套学习计划：[v7 嵌入式 Linux 网络软件开发计划](C:/.a/学习计划v7)（一套 Markdown 编写的 12~16 周结构化学习路径，含阶段、checklist 和退出标准）
> 数据存储：`data/` · 运行日志：`logs/`

---

## 这是什么

study_trace 是一个 **Python/Tkinter 桌面应用**，帮助你：

- **每日记录** — 学了什么、学了多久、状态如何、卡在哪里
- **自动分析** — 周/月度数据统计、趋势、画像完整度
- **计划联动** — 与结构化学习计划 v7 对接，跟踪阶段进度和 checklist
- **保留证据** — 生成可追溯的学习周报，记录可运行证据

整套系统围绕三个问题设计：

> **我学了什么？→ 我学得怎么样？→ 下一步学什么？**

---

## 快速开始

### 环境要求

- Python 3.10+
- 无需安装额外依赖（仅使用标准库）
- Tkinter（通常随 Python 自带）

### 启动

```powershell
Set-Location C:\.a\study_trace
.\windows-setup.cmd
python -m study_trace
```

默认入口启动或复用 `http://127.0.0.1:5280` 的本机 Web 服务；`python -m study_trace desktop` 保留 Tkinter。
`windows-stop.cmd` 只停止经过身份、PID、端口和命令行校验的 Web 进程，不操作计时器。


### 第一次使用

```bash
# 查看当前学习状态
python -m study_trace status

# 查看 v7 计划进度
python -m study_trace plan

# 生成周报（Markdown）
python -m study_trace report

# 导出计划为 Markdown 概览
python -m study_trace plan-export

# CLI 快捷记录
python -m study_trace log --content "TCP echo" --hours 2
```

导出 CSV：

```bash
python -m study_trace export --format csv
python -m study_trace export --format csv -o data/records.csv
```

更多用法见 [USAGE.md](USAGE.md)（面向用户的完整使用说明书）。

---

## 核心功能

### 📝 每日问卷（GUI）

`python run.py` 打开 Tkinter 表单，支持：

- 学习/休息记录
- 学习块编号、时长（小时）、类别、状态
- 卡点记录与下一步计划
- 练习正确率统计
- STATUS.md 字段同步
- 单实例锁防止重复打开
- 时间重叠警告：来自 study-assistant 预填的时长会弹出确认提示
- 睡眠不足警告：sleep_hours < 7 时提示降负荷
- 周日约束提醒：周日提交 type=study 时弹出提醒
- 块-时一致性校验：blocks 总时长与 duration_hours 偏差 > 1h 弹窗提醒
- 掌握度锚定：1~5 自评附带描述（几乎没懂 → 完全掌握可教别人）

当前学习块：块① 07:15-08:45、块② 09:00-10:30、块③ 10:45-12:15、块④ 14:10-15:40、块⑤ 19:00-20:30、块⑥ 20:40-22:10、块⑦ 22:20-23:50。

周报会在报告视图中按学习内容推断缺失的类别、材料类型和学习动作，并标注“推断”；推断结果不会写回或改动学习记录。

### 💬 对话式录入

`python -m study_trace checkin` 保留 GUI 的同时提供逐题对话入口。默认确认学习/休息、记录日期、实际内容、实际时长、卡点和可验证结果；`--details` 才继续逐项询问状态和下一步，可选项不回答就保持未记录。

- 记录日期是今天且有 `study-assistant` 今日计时时，才会询问两套时间是否重叠，绝不自动合计。
- 保存前只展示草稿；只有输入 `确认保存` 才会写入主记录，且不会同步外部 `STATUS.md`。
- 对接聊天 agent 时可用 `python -m study_trace checkin --questions --type study --record-date 2026-07-21 --assistant-hours 1.5` 读取同一套问题结构。项目不内置云端模型或 API 密钥。

### 📊 分析命令

| 命令 | 输出 |
|---|---|
| `status` | 当前状态快照（含计划进度） |
| `weekly` | 本周 vs 上周 JSON |
| `monthly` | 本月 vs 上月 JSON |
| `trends` | 过去 4 个完整周趋势 |
| `summary` | 全量摘要 JSON（刷新缓存） |
| `syllabus` | 学习计划知识点树 |
| `report` | 结构化周报（过去 7 天，带时间戳写入 `logs/`） |
| `plan` | v7 计划进度 JSON |
| `plan-export` | v7 计划导出为 Markdown 概览 |
| `log` | CLI 快捷记录 |
| `checkin` | 逐题对话式记录；确认保存前不写主数据 |
| `export` | 导出学习记录（支持 --format csv） |
| `query` | （暂未实现）按日期/类别过滤记录 |

`status` 输出中的 `total_records` 是 JSON 原始条目数，同一天的多条记录会分别计数；`unique_study_days` 是去重后的学习日期数。两者不是同一个指标。

### 👤 用户画像

自动检测画像缺口并生成追问，涵盖 7 个维度：

- 学习目标、每日约束、薄弱知识点聚类
- 学习动机、学习习惯、项目经验、面试准备

### 📟 CLI 快捷记录

不开 GUI 直接记录学习日志：

```bash
python -m study_trace log --content "多进程 TCP echo" --hours 2 --status 流畅 --blocks 3 4
python -m study_trace log -c "epoll" -t 1.5 -s 一般 --mastery 4 --sleep 7.5 \
  --estimate 90 --v7-task-ref phase1-week1 --must-status done
```

参数：`--content/-c`、`--hours/-t`、`--blocks/-b`、`--status/-s`、`--category`、`--stuck`、`--sleep`、`--mastery`（1-5）、`--material`、`--action`、`--v7-task-ref`、`--estimate`（分钟）、`--must-status`、`--variance-reason`、`--status-done`、`--status-green`、`--status-blocked`、`--status-next`、`--status-must`、`--status-should`、`--status-could`、`--notes`

---

## 项目结构

```
study_trace/
├── study_trace/            # 核心包
│   ├── __init__.py         # 包定义（版本 0.3.0）
│   ├── __main__.py         # CLI 入口 → GUI 或分析命令
│   ├── gui.py              # Tkinter 每日问卷表单
│   ├── dialogue.py         # 对话式事实收集、草稿与确认保存
│   ├── storage.py          # 数据存储层（JSON 读写 + 原子写入 + 备份）
│   ├── analyze.py          # 状态/周/月/趋势/摘要/周报分析
│   ├── syllabus.py         # study-assistant 联动（只读+写入）
│   ├── status_md.py        # 外部 STATUS.md 读写
│   ├── profile.py          # 用户画像缺口检测
│   └── plan_progress.py    # v7 计划进度管理
├── data/                   # 数据文件
│   ├── study_log.json      # 主记录
│   ├── study_log.json.bak  # 自动备份
│   ├── summary.json        # 派生摘要缓存
│   ├── plan_v7.json        # v7 计划结构化数据
│   └── profile_history.jsonl  # 画像完整度历史快照
├── logs/                   # 周报输出 + 系统运行日志
│   └── system.log          # 运行时日志（错误/警告）
├── tests/                  # 测试
│   ├── test_storage.py
│   ├── test_analyze.py
│   ├── test_analyze_extra.py
│   ├── test_profile.py
│   ├── test_syllabus.py
│   ├── test_status_md.py
│   ├── test_plan_progress.py
│   ├── test_integration.py     # 端到端集成测试（pytest）
│   └── check_integration_raw.py  # 旧版集成测试（独立脚本）
├── study_product/          # 学习产出代码
├── .reasonix/              # AI 协作运行态文件
├── AGENTS.md               # AI 操作手册（给 AI agent 读）
├── USAGE.md                # 用户使用说明书
└── run.py                  # 启动 GUI 的快捷脚本
```

---

## 数据模型

学习记录顶层格式：

```json
{
  "version": 1,
  "records": [
    {
      "date": "2026-07-17",
      "type": "study",
      "duration_hours": 1.0,
      "blocks": [6],
      "content": "单进程 TCP echo",
      "category": "编码 | 项目",
      "status": "流畅",
      "mastery": 4,
      "stuck_point": "无",
      "next_start": "多进程 echo",
      "sleep_hours": 8.0,
      "material_type": ["项目实战"],
      "action_type": ["调试/排查"],
      "exercise_correct": 3,
      "exercise_total": 5,
      "v7_task_ref": "phase1-week1",
      "estimate_minutes": 90,
      "must_status": "done",
      "variance_reason": "",
      "task_mode": "挑战",
      "support_level": "独立",
      "status_done": "今日实际完成",
      "status_green": "可运行证据",
      "status_blocked": "今日阻塞",
      "rest_reason": ""
    }
  ]
}
```

统计口径注意：

- `total_hours` 按天去重相加，同日多条正时长合并
- 两套时间（问卷 `duration_hours` 与 study-assistant `timeLog`）**互不重叠时才能合计**
- `estimate_calibration` 只统计有正数 `estimate_minutes` 的 study 记录；`actual_estimate_ratio` 是实际/预计总分钟比例，`median_variance_ratio` 是逐条偏差 `(实际-预计)/预计` 的中位数
- `task_mode_distribution` 与 `support_level_distribution` 只统计明确填写的学习记录；旧记录缺失时不会被自动推断或补写
- 见 [AGENTS.md §6](AGENTS.md#6-统计口径) 完整口径说明

---

## 与学习计划 v7 的联动

**[学习计划 v7](C:/.a/学习计划v7)** 是一套用 Markdown 文件编写的结构化学习路线图，覆盖从环境搭建 → 并发网络编程 → C++17 → EdgeLink 项目 → ARM64 迁移 → 面试投递的完整路径。它定义了 8 个阶段：

- 每个阶段含 checklist、交付物和退出标准
- `data/plan_v7.json` 是本工具对该计划的结构化镜像，跟踪每个条目的完成状态
- 分析命令 `plan` 和 `status` 自动读取进度

| 阶段 | 内容 |
|---|---|
| 0 | 执行系统与环境启动（已完成） |
| 1 | 进程、调试与测试工具链 |
| 2 | 并发与网络编程核心 |
| 3 | 求职必需的 C++17 |
| 4 | 主项目 EdgeLink |
| 5 | ARM64 迁移与嵌入式 Linux |
| 6 | 面试与实习投递 |
| 7 | 三方向选择与岗位映射 |

`data/plan_v7.json` 跟踪每个阶段的 checklist、交付物和退出标准。  
分析命令 `plan` 和 `status` 自动读取进度。  

`plan-export` 命令可将 JSON 导出为可读的 Markdown 概览：

```bash
python -m study_trace plan-export
python -m study_trace plan-export -o docs/plan-overview.md
```

**数据流向**：plan_v7.json 是主数据源，Markdown 导出由 JSON 生成（非反向同步）。

---

## 与 study-assistant 联动

**[study-assistant](C:/.a/study-assistant)（学习助手）** 是一个独立的 React + Express 应用，使用本地 JSON 文件管理知识点树、计时和练习统计。study_trace 可自动检测并读取其数据目录：

- 项目路径：`C:/.a/study-assistant`（与 study_trace 同盘符的邻项目）
- 数据位置：`server/data/learn/plans/`
- 自动检测：按环境变量 → 邻项目 → 旧路径的优先级查找

- **只读**：加载知识点、今日学习时间、练习统计
- **写入**：通过 study-assistant Server API 标记知识点完成、累加学习时间、追加薄弱点

写入受安全边界保护：不因模糊匹配自动标记完成，不把单次卡住固化为长期薄弱点，也不直接覆盖计划 JSON。写入前需启动本机 Server（默认 `http://127.0.0.1:3001`）；端口不同时用 `STUDY_ASSISTANT_API_URL` 指向完整的 `/api/learn` 地址。

### 路径检测

按环境变量 `STUDY_ASSISTANT_DIR` / `STUDY_ASSISTANT_PLANS_DIR` → 邻项目 `C:/.a/study-assistant` → 旧路径自动查找。
检测失败时在 `status` 输出中附带设置提示。

---

## AI 协作

本仓库包含 [AGENTS.md](AGENTS.md) — 一份专门给 AI agent（如 Reasonix）阅读的操作手册，定义了：

- 每次会话的启动流程
- 数据流的真实走向
- 统计口径和异常检查
- 学习反馈规范（不过度推断）
- 外部联动安全边界

---

## 开发与测试

```bash
# 安装测试依赖
python -m pip install -r requirements-dev.txt

# 运行全部测试
python -m pytest -q

# 按模块
python -m pytest tests/test_storage.py -q
python -m pytest tests/test_analyze.py tests/test_analyze_extra.py -q
python -m pytest tests/test_profile.py -q
python -m pytest tests/test_syllabus.py -q
python -m pytest tests/test_plan_progress.py -q

# 集成测试（pytest 版，mock 外部联动，0.5s 内完成）
python -m pytest tests/test_integration.py -q

# 旧版集成测试（独立脚本，不在 pytest 收集范围）
python tests/check_integration_raw.py

# 编译检查
python -m compileall -q study_trace run.py
```

测试依赖由 `requirements-dev.txt` 固定：`pytest`、`freezegun`。
测试不读写真实 `data/`、`.reasonix/` 或 `logs/system.log`；需要隔离 CLI 子进程时可设置 `STUDY_TRACE_DATA_DIR`。若命令会同步外部 `STATUS.md`，还需将 `STATUS_MD_PATH` 指向临时文件。

集成测试（pytest 收集）：
```bash
python -m pytest tests/test_integration.py -q
```

---

## 核心原则

1. **睡眠底线 ≥ 7 小时**，不足时建议降负荷
2. **周日全天休息**，不安排技术学习
3. **卡住 30 分钟**应记录并切换任务
4. **两套时间**（问卷 vs 外部）不擅自合计
5. **不自主推进计划**：阶段转换需要用户确认或可验证证据
6. **STATUS.md 合并写入**：保留手动编辑内容，不覆盖
7. **数据自动校验**：save() 时检查字段类型和枚举值，非法数据会拒绝写入并记录诊断

## 已知限制

- **计划推进自动化**：checklist 完成状态和阶段推进需手动或 AI 调用 API，不会根据学习内容自动判定
- **query 命令**：当前不支持按日期/类别/状态过滤导出记录
- **G 测试覆盖**：GUI 和外部联动部分缺少 mock 测试，建议修改联动逻辑后手动验证

---

## 许可证

内部使用 · 学习追踪工具
