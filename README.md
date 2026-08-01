# study_trace

`study_trace` 是阶段二学习的每日执行入口。它把路线、理论和实践证据分开管理，并用确认后的当前动作记录形成闭环。

## 三套系统的职责

| 系统 | 职责 |
|---|---|
| `C:\.a\学习计划v7` | 路线、阶段二任务图、检查点、产物与验收条件 |
| `C:\.a\study-assistant` | 理论讲解、练习、薄弱点和理论计时明细 |
| `C:\.a\study_trace` | 每日入口、实践进度、总计时、AI 收尾与复盘数据 |

实践顺序只由 `phase2_tasks.json` 和确认后的学习记录决定。`study_trace.execution_read_model` 是唯一执行读模型：它先应用 runtime catalog 的稳定 revision、audit correction/revocation 和 confirmed-record authority，再一次性派生当前 action、任务进度与 review queue。理论完成不会自动完成实践，实践完成也不会改写理论状态。

## 阶段二试点合同

路线源 `phase2_catalog.json` 使用 canonical schema v5；日常读取的 `phase2_tasks.json` 是由它生成并带原始字节哈希的 runtime schema v4。试点仅限 `phase2-t0-01` 的 `task-capability-v1`；`phase2-t0-02` 及后续任务仍为 `checkpoint-closure-v1`。阶段退出保持 `required-tasks-v1`，不启用能力图退出。

目录编译和执行读取保持分层：`C:\.a\学习计划v7\tools\phase2_compiler.py` 负责 canonical -> runtime/激活页及 ID registry 合同；本仓库只读取 validated runtime catalog，不编译或修改路线。日常 adapter 负责加载文件，`execution_read_model` 负责投影，确认记录仍只能通过 closeout lifecycle 写入。

T0-01 只有人工确认后的 `confirmed_closeout_v2` 才能完成任务，证据采用 `task-evidence-v2`，绑定停止的 action 计时、verifier、必需产物的 Git blob、任务证据和人工回答。后续旧模型继续使用 `confirmed_closeout_v1` 与 `green-evidence-v1`。系统不设置每周检查点数量配额；v2 独立通过后，理论与实践分别按 **1 / 3 / 7 / 14 / 30** 天自适应复习，失败只强化对应维度，不撤销历史事实。所有保存和阶段推进都需要人工确认。`generative_help_used` 是用户确认的事实；系统不能技术证明用户是否曾在其他设备查看答案。

## 启动

首次使用或前端依赖变化后：

```powershell
Set-Location C:\.a\study_trace
.\windows-setup.cmd
```

日常启动：

```powershell
Set-Location C:\.a\study_trace
python -m study_trace
```

默认入口启动或复用 `http://127.0.0.1:5280` 的本机 Web 服务并打开浏览器。也可以双击 `daily_checkin.bat` / `windows-start.cmd`；`windows-stop.cmd` 只停止经过身份、PID、监听端口和命令行校验的 Web 进程，不会停止或清空计时器。

```powershell
python -m study_trace web --no-open  # 前台启动，不打开浏览器
python -m study_trace desktop        # 保留的 Tkinter Dashboard
```

`desktop.bat` 和 `python run.py` 也保留 Tkinter 入口。浏览器关闭不等于服务或计时停止；重新打开页面会恢复持久化计时状态。

Web 路由直接调用 Python application services，不启动 CLI 子进程。记录、计时、草稿和导出仍写入本机 `data/`；实践证据仍只在 `C:\VMs\Shared\work` 的当前声明范围内读写。Web 不能修改本地 catalog、任务目录、端口、AI/Joplin 配置或凭据，也不提供 token 回显；这些内容只能通过本机文件或环境变量修改。

Dashboard 固定显示：

- 首个未闭环任务、复习或强化动作；
- 对应的 study-assistant 理论入口；
- `C:\VMs\Shared\work` 下的实践目录和白名单产物；
- 可启动、暂停、继续、结束的总计时器；
- 半自动 AI 收尾问题、证据和确认保存按钮；
- Joplin 任务笔记入口。

## 每日闭环

1. 选择当天精力 `low / normal / high`，可选填最晚收尾时刻。
2. 只执行当前动作。精力低可跨天；精力高则闭环后刷新领取下一项。
3. 用 study_trace 计时器记录总专注时间。study-assistant 时间只显示为理论明细，不相加。
4. 结束计时后生成收尾草稿，回答系统提出的事实问题。
5. T0-01 的 `done` 必须同时满足理论检查、独立实践、`task-evidence-v2`、停止的 action 计时和用户确认。
6. 后续旧模型仍按检查点 Green 合同保存 `done / partial / deferred / blocked`；下一次从系统选择的首个未闭环动作继续。

源码、文件时间戳或一句“运行过”不能单独证明通过。T0-01 必须重算 task evidence；旧模型 Green 文件必须位于共享工作目录的允许范围内，并通过 `green-evidence-v1` 确定性校验。

### 当前能力未通过时

忘记概念、闭卷解释失败、不能独立实践、verifier 失败或证据不一致时，保留对应维度为“未通过/未验证”，不要确认完成。先记录具体失败点，再学习当前执行卡指定材料并写下纠正结果；之后必须重新闭卷口述或独立实践，不能把“重新看过”当成通过。如果当天仍未通过，结束计时后可确认保存诚实的 `partial`，写明失败点、纠正情况和下一动作；系统不会推进当前动作。完整流程见 [USAGE.md](USAGE.md#忘记解释不出或无法独立完成时)。

## 弹性与阶段边界

系统不要求预估分钟数，也不会一次堆出整天任务：

- `low`：只保链，未完成就跨天继续；
- `normal`：闭环当前动作后再决定；
- `high`：闭环后刷新，可继续领取下一动作；
- `--stop-at HH:MM`：到点收尾边界，不是预计用时。

阶段二必修轨道包含 T0-T3、N1、N2 和一次 TCP 状态/抓包观察。C 线程池、load generator 与正式基准报告在增强轨道，不阻塞阶段三。阶段 6 只有在“阶段 2 必修任务全部完成、人工确认阶段 2 通过、单独明确激活阶段 6”三项同时成立后才开启；阶段二完成或批准都不会自动投递。

理论事实只从 study-assistant 的 `GET /api/study-trace/plans` 集成接口读取。`studied` 表示已学习/已有正文，不表示已掌握；正文可用、答题证据、薄弱点和未来 Mastery 分开记录。Server 不可用时执行卡仍可生成，但不会猜测理论状态。

## CLI

```powershell
# 当前执行卡
python -m study_trace daily-plan --readiness normal --stop-at 22:10
python -m study_trace daily-plan --track enhancement --format json

# 计时
python -m study_trace timer start --json
python -m study_trace timer pause --json
python -m study_trace timer resume --json
python -m study_trace timer stop --json
python -m study_trace timer status --json

# 半自动收尾
python -m study_trace closeout prepare
python -m study_trace closeout prepare --no-ai
python -m study_trace closeout save --draft <draft.json> --confirm `
  --outcome partial --summary "实际完成内容" --blocker "无"
python -m study_trace verify --format json
python -m study_trace review list --json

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

## AI 与 Joplin

AI 配置默认读取 `C:\.a\study-assistant\server\.env` 中的：

```text
OPENAI_API_KEY=
OPENAI_BASE_URL=
OPENAI_MODEL=
```

也可使用 `STUDY_TRACE_AI_API_KEY`、`STUDY_TRACE_AI_BASE_URL`、`STUDY_TRACE_AI_MODEL` 覆盖。AI 只收到任务定义、理论统计、匹配的计时会话以及任务输出白名单中的文件元数据/有限文本片段。模型输出只是草稿，不能直接写记录。

Joplin 只通过 Data API 工作，不读取或写入数据库文件。把 `JOPLIN_TOKEN` 放在环境变量或上述共享 `.env` 中，并在 Joplin 启用 Web Clipper 服务。任务笔记可创建；收尾内容只在确认后追加，绝不覆盖整篇笔记。

## 数据

主记录：`data/study_log.json`

```json
{
  "type": "study",
  "record_schema": "task-attempt-v2",
  "authority": "confirmed_closeout_v2",
  "task_id": "phase2-t0-01",
  "task_revision": 2,
  "execution_model": "task-capability-v1",
  "action_id": "task:phase2-t0-01:r2:capability-gate",
  "theory_result": "passed",
  "practice_result": "passed",
  "evidence_level": "independent",
  "outcome": "done",
  "outcome_summary": "独立重写并严格运行三次",
  "evidence": ["C:/VMs/Shared/work/.../evidence/phase2-t0-01.txt"],
  "blocker": "",
  "next_action": "刷新领取 phase2-t0-02",
  "duration_hours": 0.75,
  "duration_source": "study_trace_timer",
  "support_level": "独立",
  "generative_help_used": false
}
```

计时状态保存在 `data/session_timer.json`，可编辑草稿保存在 `data/checkin-drafts/`。保存采用原子替换和备份；测试运行时通过 `STUDY_TRACE_DATA_DIR` 隔离真实数据。

`data/plan_v7.json` 只保留阶段人工批准、当前周次和 `low/normal/high` 负荷偏好。阶段二任务状态从 `data/study_log.json` 的确认记录离散派生，不把 checkpoint 数量换算成百分比；满足必修退出条件后仍停在等待人工批准，不自动进入下一阶段。

## 开发验证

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

详细操作见 [USAGE.md](USAGE.md)，AI 操作边界见 [AGENTS.md](AGENTS.md)。
