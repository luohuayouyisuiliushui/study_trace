# study_trace 使用指南

> 阶段二学习的每日执行入口。它把路线、理论和实践证据分开管理，并用确认后的当前动作记录形成闭环。

## 0. 三套系统的分工

| 系统 | 职责 |
|---|---|
| `C:\.a\学习计划v7` | 路线、阶段二任务图、检查点、产物与验收条件（纯本地仓库） |
| `C:\.a\study-assistant` | 理论讲解、练习、薄弱点和理论计时明细 |
| `C:\.a\study_trace` | **每日入口**、实践进度、总计时、AI 收尾与复盘数据 |

实践顺序只由 `phase2_tasks.json` 和确认后的学习记录决定；理论完成不会自动完成实践，反之亦然。

## 1. 启动

### 首次使用

```powershell
Set-Location C:\.a\study_trace
.\windows-setup.cmd
```

### 日常启动（推荐）

```powershell
Set-Location C:\.a\study_trace
python -m study_trace
```

- 自动启动或复用 `http://127.0.0.1:5280` 的本机 Web Dashboard 并打开浏览器
- 也可以双击 `daily_checkin.bat` / `windows-start.cmd`
- `windows-stop.cmd` 只停止经过身份校验的 Web 进程，**不会**停止或清空计时器
- 浏览器关闭 ≠ 服务或计时停止，重新打开页面会恢复计时状态

### 其他入口

```powershell
python -m study_trace web --no-open   # 前台启动，不打开浏览器
python -m study_trace desktop          # 保留的 Tkinter Dashboard
```

`desktop.bat` 和 `python run.py` 也是 Tkinter 入口。

## 2. 每天从哪里开始（每日闭环）

Dashboard 顶部只有三个计划输入：

| 输入 | 含义 |
|---|---|
| 精力 | `low / normal / high`，只改变当天建议，不改变任务顺序 |
| 最晚收尾 | 可选 `HH:MM`，是停止扩展并收尾的边界，**不是**预计用时 |
| 轨道 | `required` 必修；`enhancement` 增强 |

精力规则：

- `low`：只保链，未完成就跨天继续
- `normal`：闭环当前动作后再决定
- `high`：闭环后刷新，可继续领取下一动作

### 闭环步骤

1. 选择当天精力，可选填最晚收尾时刻
2. 只执行系统显示的**一个**当前动作（禁止一次输出多个动作）
3. 用 study_trace 计时器记录总专注时间（study-assistant 的理论时间只显示，不相加）
4. 结束计时后生成收尾草稿，回答系统提出的事实问题
5. T0-01 的 `done` 必须同时满足：理论检查、独立实践、`task-evidence-v2`、停止的 action 计时、用户确认
6. 旧模型按检查点 Green 合同保存 `done / partial / deferred / blocked`，下次从首个未闭环动作继续

## 3. 左侧执行卡

包含：

- 当前任务、统一 `action_id` 与稳定指导来源 ID
- 只需执行的一个动作
- 定向理论主题与小节
- Ubuntu 路径和 Windows 共享路径
- 产物、观察点与闭环条件
- T0 是否为快速复验

三个入口按钮（由后端从执行卡派生，不能传入任意 URL/路径）：

- **打开理论** → study-assistant
- **打开工作目录** → `C:\VMs\Shared\work` 下的对应目录
- **打开 Joplin 笔记** → 通过 Data API 获取或创建任务笔记

内容归属约定：

- 个人理解、预测和纠正 → 写 Joplin
- 代码耦合的 README、设计文档 → 留在 Git 仓库
- 原始命令输出、测试结果、抓包摘要 → 写入 `evidence/`

## 4. 计时器

Dashboard 右侧按钮（CLI 等价）：

```powershell
python -m study_trace timer start --json
python -m study_trace timer pause --json
python -m study_trace timer resume --json
python -m study_trace timer stop --json
python -m study_trace timer status --json
```

状态机约束：

- `idle -> running -> paused -> running -> stopped/idle`
- 运行中不能重复 start
- 确认收尾前必须结束与当前 `action_id` 匹配的会话
- 暂停区间不计入 elapsed
- 不把 study-assistant 的 `timeSpent` 加到 elapsed

## 5. 忘记、解释不出或无法独立完成时

以下情况都视为该维度**尚未通过**：

- 不记得关键概念，无法闭卷解释
- 回答含糊、解释错误，或纠正后仍不能复述
- 看得懂旧成果，但不能独立完成实践
- 构建、运行、测试或 verifier 失败
- 证据与实际产物、Git commit 或观察结论不一致

处理顺序固定：

1. 保留真实状态为"理论未通过"或"实践未验证"，**不要**确认任务完成
2. 记录首次尝试中不会、答错或失败的具体点
3. 打开执行卡指定的理论/文档/支持性实验，针对性学习纠正
4. 在备注或 Joplin 笔记保留"原回答/失败现象 -> 正确结论 -> 纠正依据"
5. 学习后**重新执行原验收**：理论重新闭卷口述、实践重新独立完成，通过后才能改状态
6. 当天仍未通过 → 结束计时 → 生成草稿 → 明确确认后保存诚实的 `partial`，动作不前进

一次失败是保留的诊断事实，不会自动变成通过；之后真正通过时也要保留此前的薄弱点记录。

## 6. 半自动 AI 收尾

```powershell
python -m study_trace closeout prepare          # 生成草稿（调 AI）
python -m study_trace closeout prepare --no-ai  # 不调 AI
python -m study_trace closeout save --draft <draft.json> --confirm `
  --outcome partial --summary "实际完成内容" --blocker "无"
python -m study_trace verify --format json
python -m study_trace review list --json
```

AI 输出只是**草稿**，不能直接写记录；只有用户明确确认后才会保存。

### T0-01 的 `done` 合同（confirmed_closeout_v2）

1. 与当前 `action_id` 匹配的计时会话已结束
2. 理论题或闭卷口述明确纠正并通过
3. 实践动作真实完成，verifier 退出码为 0
4. `task-evidence-v2` 证明必需产物与 Git blob 一致、证据非空、人工字段完整
5. 用户审阅草稿并明确确认保存

## 7. CLI 命令速查

```powershell
# 当前执行卡
python -m study_trace daily-plan --readiness normal --stop-at 22:10
python -m study_trace daily-plan --track enhancement --format json

# 分析与计划
python -m study_trace overview
python -m study_trace weekly
python -m study_trace monthly
python -m study_trace summary
python -m study_trace report
python -m study_trace plan
python -m study_trace plan-check

# 旧数据一次性迁移（幂等且先备份）
python -m study_trace migrate-legacy
```

## 8. AI 与 Joplin 配置

AI 配置默认读取 `C:\.a\study-assistant\server\.env`：

```text
OPENAI_API_KEY=
OPENAI_BASE_URL=
OPENAI_MODEL=
```

可用 `STUDY_TRACE_AI_API_KEY` / `STUDY_TRACE_AI_BASE_URL` / `STUDY_TRACE_AI_MODEL` 覆盖。AI 只收到任务定义、理论统计、匹配的计时会话和输出白名单中的文件元数据/有限文本片段。

Joplin：只通过 Data API 工作（不读写数据库文件）。把 `JOPLIN_TOKEN` 放在环境变量或共享 `.env`，并在 Joplin 启用 Web Clipper 服务。收尾内容只在确认后**追加**，绝不覆盖整篇笔记。

## 9. 数据位置

| 数据 | 路径 |
|---|---|
| 主记录 | `data/study_log.json` |
| 计时状态 | `data/session_timer.json` |
| 可编辑草稿 | `data/checkin-drafts/` |
| 阶段偏好 | `data/plan_v7.json`（人工批准、周次、精力偏好） |
| 实践证据 | `C:\VMs\Shared\work` 声明范围内 |

保存采用原子替换 + 备份；`data/` 全部在 .gitignore 中，不会上传。

## 10. 开发验证（改动代码后）

```powershell
python -m pytest -q
python -m compileall -q study_trace run.py
python tests\check_integration_raw.py
python tools\smoke_learning_loop.py
npm run lint --prefix web
npm run test --prefix web
npm run build --prefix web
npm run test:e2e --prefix web
```

## 11. 关键原则

- 源码、文件时间戳或一句"运行过"**不能**证明通过
- 所有保存和阶段推进都需要**人工确认**
- 系统不要求预估分钟数，也不会一次堆出整天任务
- 阶段 6 只有在"阶段 2 必修全部完成 + 人工确认阶段 2 通过 + 单独明确激活阶段 6"三项同时成立后才开启
- `studied` 表示已学习，不表示已掌握；掌握与否由答题证据和薄弱点分开记录