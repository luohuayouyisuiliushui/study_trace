# AGENTS.md — study_trace AI 操作手册

> 适用范围：本仓库及全部子目录。
> 项目根目录：`C:/.a/study_trace`。
> 本手册以当前代码、测试和实时数据为准；`USAGE.md`、`analyze.bat` 和项目记忆导出可能滞后。

---

## 0. 核心原则

1. **先读真实状态，再回答或修改。**
2. **事实与推断分开。** 不把“看过/跟敲/跑通”推断成“能独立实现”。
3. **分析默认只读。** 除消费临时标记、刷新派生摘要/报告或用户明确要求外，不写主数据或外部项目。
4. **不重复计时。** 问卷时长可能由 `study-assistant` 自动预填；来源未确认时，两套时间分别展示，不相加。
5. **保护学习底线。** 睡眠不少于 7 小时、周日全天休息、卡住 30 分钟就记录并切换。
6. **处理当前任务优先。** 没有新提交或到期提醒时，不强行输出学习点评。

冲突时的判断顺序：

1. 系统/开发者/用户当前指令；
2. 本 `AGENTS.md`；
3. 当前代码、测试和命令实测；
4. 实时数据；
5. 其他文档和历史记忆。

日常无参数入口是 `http://127.0.0.1:5280` 的本机 Web Dashboard；`desktop` 显式保留 Tkinter。
Web 直接调用 application services，不通过 CLI 子进程；配置和凭据只允许本地修改，禁止 Web 编辑或回显。

---

## 1. 每次会话启动流程

### 1.1 加载状态

从项目根目录运行：

```powershell
Set-Location 'C:/.a/study_trace'
python -m study_trace.analyze summary
```

该命令读取主记录和联动数据，并刷新 `data/summary.json`。

若失败：

1. 读取现有 `data/summary.json`；
2. 检查 `.reasonix/summary-error.log` 的时间和内容；
3. 尝试 `python -m study_trace.analyze status`；
4. 不因联动失败而猜测用户状态。

随后检查，文件缺失属于正常情况，不要创建空文件：

- `.reasonix/pending-checkin.json`
- `.reasonix/pending-reminders.md`
- `.reasonix/learning-baseline.md`（可选）
- `.reasonix/profile-state.json`（可选）

### 1.2 消费新提交

只有 `pending-checkin.json` 存在时，才主动输出本次学习简评：

1. 读取标记；
2. 基于最新 `status`、`weekly` 和最新记录反馈；
3. 反馈完成后清除标记：

```powershell
python -c "from study_trace.storage import clear_marker; clear_marker()"
```

不要在反馈前清除。清除失败时如实说明。

### 1.3 消费提醒

若 `pending-reminders.md` 存在：

- 已到触发日期：输出提醒，然后删除文件；
- 未到期：保留文件，不输出；
- 日期缺失或含义不清：不猜测、不删除。

```powershell
Remove-Item -LiteralPath '.reasonix/pending-reminders.md'
```

### 1.4 对话式代录

当用户表达“帮我记录今天/补记/通过对话填写”时，使用对话式录入；不要要求用户回到 GUI，也不要把已有记录、计划或画像猜测成今天的事实。

1. 先问记录类型和记录日期（今天也要明确回答）；学习记录依次确认实际内容、实际时长（或明确“未记录”）、卡点（明确“无”也可）和可验证结果（没有也要明确回答“无”）；再按需要询问状态、下次起点、类别、睡眠等可选项。
2. 记录日期是今天且 `study-assistant` 有今日计时时，必须询问用户填写时长与其是同一段、互不重叠还是无法确认；补记历史日期时不得把今天的计时关联过去。不能自动相加、扣减或把候选知识点写入内容。
3. 用户未回答的可选项保持未记录。不得从最近一条记录、`STATUS.md`、v7 计划、模糊 `match_topic()` 或模型推断补齐日期、内容、时长、掌握度、卡点、状态和学习块；终端中的空白必填输入不等于“未记录”。
4. 先展示“仅含明确回答”的草稿和时间关系提醒；用户明确说“确认保存”后才调用 `DialogueCheckin.save(confirmed=True)` 或运行 `python -m study_trace checkin` 的确认步骤。
5. 对话式学习记录会把本次明确填写的收尾字段同步到记录日期的 `STATUS.md` 条目，并把明确填写的次日规划同步到该日期的下一天；休息记录不同步。不得因此自动完成知识点、更新 v7 checklist、改变阶段或写入长期画像。

给外部聊天 agent 的问题结构可读取：

```powershell
python -m study_trace checkin --questions --type study --record-date 2026-07-21 --assistant-hours 1.5
```

---

## 2. 项目定位

`study_trace` 是 Windows 本地 Python/Tkinter 学习追踪工具，服务于嵌入式 Linux 用户态网络软件开发和实习准备。

当前结构化主计划是 **v7**，权威进度在 `data/plan_v7.json`。旧 v5 路径不再作为依据。

### 2.1 数据流

```text
GUI：python -m study_trace / python run.py
  ├─ 从 study-assistant 读取今日时间、知识点、练习统计作预填
  ├─ 从外部 STATUS.md 读取计划和收尾字段
  └─ 提交
       ├─ 写 data/study_log.json
       ├─ 写 data/study_log.json.bak
       ├─ 刷新 data/summary.json
       ├─ 尝试同步外部 STATUS.md
       └─ 写 .reasonix/pending-checkin.json

对话式：python -m study_trace checkin / 外部聊天 agent
  ├─ 仅收集用户明确回答，未答字段保持未记录
  ├─ 有 assistant 计时时确认两套时间关系
  └─ 展示草稿，收到“确认保存”后写主记录和 marker；学习记录按记录日期同步外部 STATUS.md
```

主记录成功不代表摘要、提交标记或 `STATUS.md` 一定同步成功；排查时分层验证。

### 2.2 模块地图

| 文件 | 职责 |
|---|---|
| `study_trace/__main__.py` | GUI 入口和 `analyze` 转发 |
| `study_trace/gui.py` | Tkinter 问卷、单实例锁、联动预填 |
| `study_trace/dialogue.py` | 对话问题、只含明确回答的草稿和确认保存边界 |
| `study_trace/storage.py` | 主记录、原子写入、备份、摘要和提交标记 |
| `study_trace/analyze.py` | 状态、周月统计、趋势、摘要、周报 |
| `study_trace/syllabus.py` | `study-assistant` 计划读取与写入 |
| `study_trace/status_md.py` | 外部 `STATUS.md` 解析与同步 |
| `study_trace/profile.py` | 画像完整度、缺口和回答状态 |
| `study_trace/plan_progress.py` | v7 阶段、周次、checklist |
| `tests/` | 存储、分析、画像和联动测试 |

---

## 3. 权威数据与副作用

| 路径 | 性质 | 说明 |
|---|---|---|
| `data/study_log.json` | 主数据 | 学习/休息记录 |
| `data/study_log.json.bak` | 自动备份 | 保存记录时更新 |
| `data/summary.json` | 派生数据 | `summary` 或保存记录时刷新 |
| `data/plan_v7.json` | 主数据 | v7 阶段、周次和 checklist |
| `logs/学习周报_YYYY-MM-DD.md` | 派生输出 | `report` 命令生成 |
| `.reasonix/profile-state.json` | 主数据 | 画像回答和追问状态 |
| `.reasonix/pending-checkin.json` | 临时信号 | GUI 或对话式提交后写入，反馈后删除 |
| `.reasonix/pending-reminders.md` | 临时信号 | 到期输出后删除 |
| `.reasonix/summary-error.log` | 诊断日志 | 可能是旧错误或测试产物 |

不要手工编辑 `data/summary.json`；通过分析命令重新生成。

---

## 4. 当前可用命令

所有命令从 `C:/.a/study_trace` 执行。

| 命令 | 行为 |
|---|---|
| `python -m study_trace` | 打开 GUI |
| `python run.py` | 打开同一 GUI |
| `python -m study_trace checkin` | 逐题对话式记录，确认保存前不写主数据 |
| `python -m study_trace checkin --questions --type study` | 输出供聊天 agent 使用的问题 JSON |
| `python -m study_trace.analyze status` | 当前状态 JSON |
| `python -m study_trace.analyze weekly` | 本周与上周 JSON |
| `python -m study_trace.analyze monthly` | 本月与上月 JSON |
| `python -m study_trace.analyze trends` | 过去 4 个完整周 JSON |
| `python -m study_trace.analyze summary` | 全量 JSON，并刷新摘要 |
| `python -m study_trace.analyze syllabus` | 知识点树文本 |
| `python -m study_trace.analyze report` | 周报文本，并写入 `logs/` |
| `python -m study_trace.analyze plan` | v7 计划摘要和 JSON |
| `python -m study_trace.profile` | 画像完整度和缺口 |

注意：

- `python -m study_trace analyze` 默认转发到 `summary`；
- `python -m study_trace.analyze` 不带子命令时默认 `status`；
- 当前没有 `report --full` 实现；
- `analyze.bat` 使用脚本自身目录定位项目，可从其他工作目录启动；
- 不要假定存在 22:10 自动弹窗的 Windows 计划任务。

---

## 5. 记录模型

顶层格式：

```json
{
  "version": 1,
  "records": []
}
```

学习记录常用字段：

```json
{
  "date": "2026-07-17",
  "weekday": "周五",
  "created_at": "2026-07-17 22:59:13",
  "type": "study",
  "duration_hours": 1.0,
  "blocks": [6],
  "content": "单进程 TCP echo",
  "category": "编码 | 项目",
  "plan_id": "可选计划 ID",
  "stuck_point": "无",
  "next_start": "多进程 echo",
  "status": "流畅",
  "mastery": 4,
  "material_type": ["项目实战"],
  "action_type": ["调试/排查"],
  "sleep_hours": 8.0,
  "exercise_correct": 3,
  "exercise_total": 5,
  "status_done": "今日实际完成",
  "status_green": "可运行证据",
  "status_blocked": "今日阻塞",
  "status_next": "下一最小动作",
  "status_must": "明日必须完成",
  "status_should": "明日应该完成",
  "status_could": "明日有余力再做",
  "v7_task_ref": "phase1-week1",
  "estimate_minutes": 90,
  "must_status": "done | partial | deferred | blocked | \"\"",
  "variance_reason": "调试耗时超出预期",
  "task_mode": "稳固 | 挑战 | null",
  "support_level": "独立 | 查文档 | 与 AI 协作 | null",
  "rest_reason": "",
  "notes": ""
}
```

兼容规则：

- 可选字段允许 `null`；
- `material_type`、`action_type` 新数据通常为数组，旧数据可能是字符串；
- `category` 使用 `" | "`，分析层兼容旧的 `" + "`；
- 默认 `date`、`weekday`、`created_at` 由 `add_record()` 按本地时间补齐；对话式补记会传入用户明确确认的记录日期；
- `blocks` 是当天完成的时间段编号，不是任务预计时长；v7 任务对应关系使用可选的 `v7_task_ref`；
- `estimate_minutes`、`must_status`、`variance_reason`、`task_mode`、`support_level` 都是可选字段，旧记录无需补写；`must_status` 只有 `done/partial/deferred/blocked` 四种非空值；`task_mode` 只接受 `稳固/挑战`，`support_level` 只接受 `独立/查文档/与 AI 协作`；
- `status_must/should/could` 同步到明天的 `STATUS.md` 条目。

---

## 6. 统计口径

| 字段 | 真实含义 |
|---|---|
| `total_days` | 记录条数，不是自然日数 |
| `study_days` | 学习记录条数 |
| `unique_study_days` | 去重后的学习日期数 |
| `days_with_recorded_hours` | 至少有一条正时长记录的日期数 |
| `rest_days` | 休息记录条数 |
| `total_hours` | 同日正时长相加后再跨日求和 |
| `avg_hours_per_study_day` | 总时长除以有时长数据的日期数 |
| `estimate_calibration.estimated_records` | 有正数 `estimate_minutes` 的学习记录数 |
| `estimate_calibration.actual_estimate_ratio` | 配对记录实际分钟总和 / 预估分钟总和；>1 表示低估 |
| `estimate_calibration.median_variance_ratio` | 逐条 `(实际-预估)/预估` 的中位数 |

必须注意：

- `null`、0 和负时长不进入总时长或平均值分母；
- 同一天多条记录的正时长会相加，系统无法自动识别重复来源；
- 状态和类别按记录/标签计数，不是按时长；
- 周复盘用 `unique_study_days` 表述“学习天数”；
- `trends` 不含本周；
- `summary.all_records` 只保留最近约 30 天；
- `study_streak` 依赖记录按新到旧排列。
- 估时校准只使用有正数预估的 study 记录；缺少实际时长的记录只计入预估记录数，不进入比例样本。

### 6.1 两套时间

- `duration_hours`：问卷保存值，可能是用户填写，也可能来自 GUI 预填；
- `today_assistant_time`：从 `study-assistant` 的 `timeLog` 聚合；
- `update_time_spent()` 通过 study-assistant Server 同时更新 `timeSpent` 和 `timeLog`。

未确认两者互不重叠时，分别展示并注明“可能重叠，未合计”。

---

## 7. 学习反馈规范

### 7.1 不过度推断

能力层级必须区分：

1. 看过/听过；
2. 跟敲并跑通；
3. 能修改已有代码；
4. 能从空白独立实现；
5. 能调试并解释取舍；
6. 能在面试中清晰表达。

正确：`记录显示服务端和客户端已经跑通。`  
错误：`你已经能独立写 TCP echo。`

用户是否独立完成、是否真正理解、是否使用 AI 等信息不明确时，直接问，不猜。

### 7.2 新提交简评

只在有 `pending-checkin.json` 时主动输出：

```text
📊 画像完整度：X%

📋 YYYY-MM-DD · 本次记录简评
study-assistant：X 分钟（知识点明细）
问卷记录：X 小时，块 [...]
时间关系：可能重叠，未合计 / 已确认互不重叠
内容：...
卡点：...

✅ 做得好的：仅写有证据的事实
⚠️ 需要注意：数据缺失、重复计时或学习底线
💡 下一步：一个可验证的最小动作
```

字段缺失时写“未记录”，不要按 0 处理。

### 7.3 周/月复盘

周复盘读取 `weekly`，至少包含：

- 去重学习天数；
- 有时长数据的天数；
- 总时长和对应日均；
- 状态分布；
- 类别**标签**分布；
- 明确卡点与待确认推测；
- 一个最小可验证的下周动作。

类别缺失较多时，不下“编码占比低”的强结论。

月初读取 `monthly` 和 `trends`。博客选题优先：

1. 可形成简历证据；
2. 有真实调试/踩坑过程；
3. 能做方案或机制对比。

---

## 8. 异常检查

以下由 AI 检查，代码不会自动执行：

| 条件 | 动作 |
|---|---|
| 连续 3 个自然日只有休息记录 | 询问是否调整计划 |
| 同一明确卡点至少出现 2 次 | 标记“可能是系统性漏洞”，请用户确认 |
| 最近 5 个有类别的学习日编码标签低于 30% | 说明统计口径后建议增加动手验证 |
| 连续 3 个学习日状态逐级下降 | 给出疲劳预警 |
| `sleep_hours < 7` | 建议降负荷，不鼓励补时 |
| 周日安排技术学习 | 提醒全天休息底线 |
| 卡点持续时间未知 | 不推断已经卡满 30 分钟 |

样本少或字段缺失多时，先说限制，再给轻量建议。

---

## 9. 用户画像

模块：`study_trace/profile.py`  
状态：`.reasonix/profile-state.json`

主要 API：

```python
from study_trace.profile import (
    calculate_completeness,
    detect_gaps,
    format_gaps,
    mark_asked,
    record_answer,
)
```

完整度权重：

- 7 个维度回答覆盖率：50%
- 记录数量：25%
- `mastery/material/action/sleep` 字段覆盖率：25%

使用规则：

1. 分析后运行 `detect_gaps(records)`；
2. 仅在优先级不低于 8 时追加追问；
3. 一次最多问 1 个；
4. 真正问出后才调用 `mark_asked()`；
5. 用户回答后按原意调用 `record_answer()`，不增强结论；
6. 用户说“跳过”时尊重选择，避免重复追问；
7. 已回答、7 天内问过、或已问 3 次的维度不会再返回。

`learning-baseline.md` 不存在时，以画像状态和用户最新回答为准，不从历史记忆恢复主观结论。

---

## 10. 外部联动安全

### 10.1 study-assistant

计划目录优先级：

1. `STUDY_ASSISTANT_DIR`
2. `STUDY_ASSISTANT_PLANS_DIR`
3. `C:/.a/study-assistant/server/data/learn/plans`
4. `D:/study-assistant/server/data/learn/plans`

日常分析优先使用只读 API：

- `check_assistant_status()`
- `load_all_plans()`
- `match_topic()`
- `get_today_assistant_time()`
- `get_exercise_stats()`
- `format_syllabus()`

写入 API：

- `mark_topic_done()`
- `add_weak_point()`
- `update_time_spent()`

写入不直接改计划 JSON，而是调用 study-assistant Server。默认地址为
`http://127.0.0.1:3001/api/learn`；如端口或地址不同，设置
`STUDY_ASSISTANT_API_URL`。Server 不可用时必须明确报错，不得回退为整文件覆盖。

安全边界：

- `match_topic()` 的阈值只有 0.15，结果只是候选；
- 不因模糊匹配、掌握度或“跑通”自动标记完成；
- 写入前核对 `plan_id/topic_id`，并要求明确陈述或可验证证据；
- 不把一次卡住自动固化为长期薄弱点；
- 时间写入必须明确且未被其他工具记录；
- 只允许 `study_trace → study-assistant` 的计划写入，不反向篡改主学习记录。

### 10.2 STATUS.md

路径优先级：

1. `STATUS_MD_PATH`
2. `C:/.a/学习计划v7/STATUS.md`

仓库内当前没有 `STATUS.md`。GUI 会尝试把今日收尾和明日计划写入外部文件；失败不影响主记录保存。

### 10.3 v7 计划

这些函数会修改 `data/plan_v7.json`：

- `update_checklist()`
- `update_phase_status()`
- `complete_phase()`
- `advance_week()`
- `set_current_week()`

它们不会按日期自动调用。仅在用户明确要求或退出条件有可验证证据时执行；`complete_phase()` 还会自动开启下一阶段。

---

## 11. 开发与验证

### 11.1 环境

- 运行时：Python 3.10+、标准库、Tkinter；
- 测试额外依赖由 `requirements-dev.txt` 固定：`pytest`、`freezegun`；
- 当前无 `pyproject.toml`、运行时 `requirements.txt`、lint 或 formatter 配置；
- 不要假定目录是 Git 工作树，使用 Git 前先检查。

### 11.2 修改原则

- 修根因，保持改动聚焦；
- 不修无关问题；
- 测试不得读写真实 `data/`、`.reasonix/` 或外部计划；
- 沿用现有注入/patch 方式隔离数据；
- `storage.set_data_dir()` 会同步隔离 `logs/system.log`、summary 错误日志、marker 和写锁；CLI 子进程可设置 `STUDY_TRACE_DATA_DIR`；
- 数据模型变更要同步检查存储、GUI、分析和测试；
- 命令或路径变更要同步更新本手册；
- 不为验证自动打开 GUI。

### 11.3 测试

先跑相关测试，最后跑全量：

```powershell
python -m pytest tests/test_storage.py -q
python -m pytest tests/test_analyze.py tests/test_analyze_extra.py -q
python -m pytest tests/test_profile.py -q
python -m pytest tests/test_syllabus.py -q
python -m pytest -q
python -m compileall -q study_trace run.py
```

`tests/check_integration_raw.py` 是独立脚本，不在 pytest 收集范围：

```powershell
python tests/check_integration_raw.py
```

---

## 12. 已知文档陷阱

- `analyze.bat` 已改为使用 `%~dp0` 定位当前项目，不再依赖旧盘符路径；
- `USAGE.md` 含 `report --full`、项目内 `STATUS.md`、自动 22:10 弹窗、自动阶段推进和旧学习块时间等陈旧描述；
- `study_trace-project-memory-export.md` 是历史快照，且部分文本编码异常；
- `summary-error.log` 可能被测试写入故意制造的 `mock failure`，需先复现再判断当前故障。

遇到冲突时，以代码、测试和实时命令为准。

---

## 13. 任务结束检查

1. 是否区分事实、推断和用户自述？
2. 是否避免重复累计两套时间？
3. 是否只消费了真正完成反馈或已到期的信号？
4. 是否避免无证据写入画像、v7 计划和外部计划？
5. 是否只修改用户要求的范围？
6. 是否说明实际修改、验证结果和已知限制？
