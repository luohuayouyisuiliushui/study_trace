# AGENTS.md - study_trace AI 操作手册

适用范围：本仓库及全部子目录。项目根目录：`C:\.a\study_trace`。

## 1. 核心原则

1. 先读真实任务图、真实记录和真实文件，再给结论。
2. 理论状态与实践状态完全独立；不得互相推断完成。
3. 不把“看过、跟敲、文件存在、时间戳更新”推断为理解或通过。
4. 每次只执行系统选择的首个未闭环动作，允许跨天，禁止临时重排整条路线。
5. 总时间来自 study_trace 计时器；study-assistant 只提供非叠加理论明细。
6. 写主记录、追加 Joplin、更新阶段进度都必须有明确确认。
7. 不使用 Reasonix 执行本项目操作。

## 2. 会话启动

从项目根目录运行：

```powershell
python -m study_trace overview
python -m study_trace daily-plan --format json
python -m study_trace timer status --json
```

如果需要检查主数据：

```powershell
python -m study_trace validate
```

不要因为 study-assistant、Joplin 或 AI 服务不可用而猜测用户进度。执行卡仍可从任务图和 study_trace 记录确定。

## 3. 权威边界

| 来源 | 权威内容 | 可写条件 |
|---|---|---|
| `C:\.a\学习计划v7\phase2_catalog.json` | canonical schema v5 路线定义 | 修改路线时人工审查 |
| `C:\.a\学习计划v7\phase2_tasks.json` | runtime schema v4 生成目录：顺序、动作来源、产物、验收、必修/增强 | 只由目录编译器生成 |
| `data/study_log.json` | 已确认的任务能力或检查点事实 | 用户确认收尾后 |
| `data/session_timer.json` | 总专注时间会话 | 计时器状态机命令 |
| study-assistant | 理论正文、题目、理论时间、薄弱点 | 仅用其显式 API |
| `C:\VMs\Shared\work` | 实践源码、仓库文档、原始证据 | 用户实践或明确实现任务 |
| Joplin Data API | 个人理解、预测、纠正与复盘 | 创建任务笔记或确认后追加 |
| `data/plan_v7.json` | 阶段人工批准、当前周次、负荷偏好 | 阶段验收或用户明确调整后 |

`phase2_catalog.json` 使用 canonical schema v5，生成的 `phase2_tasks.json` 使用 runtime schema v4。稳定 task/checkpoint ID 不得因改文案而重编号。
试点仅限 `phase2-t0-01` 的 `task-capability-v1`；`phase2-t0-02` 及后续任务仍使用 `checkpoint-closure-v1`。阶段退出策略保持 `required-tasks-v1`，不得启用 `capability-exit-v1`。
阶段二动作和进度一律从已确认记录派生；不得写 checklist、百分比、每周检查点配额或自动推进阶段。

## 4. 每日执行

`python -m study_trace` 启动或复用 `http://127.0.0.1:5280` 的唯一日常 Web Dashboard；`python -m study_trace desktop` 保留 Tkinter。Web 直接调用 application services，不通过 CLI 子进程。数据仍只写本机；Web 不允许修改任务目录、配置或凭据，也不提供凭据回显入口。CLI 等价入口：

```powershell
python -m study_trace daily-plan --readiness normal --stop-at 22:10
```

精力输入只改变建议：

- `low`：当前动作可跨天；
- `normal`：闭环当前动作后再决定；
- `high`：闭环后刷新，可领取下一项；
- `stop_at`：停止扩展并收尾的时刻，不是任务预计分钟数。

禁止一次输出多个待执行动作。高精力也必须先闭环当前动作。

### 4.1 能力检查未通过时

本流程适用于理论遗忘、闭卷解释失败、独立实践失败、verifier 失败或证据不一致，不限于 T0-01：

1. 对应维度保持 `not_passed` 或 `unverified`，不得把“已学习、已看过、已纠正一次”写成通过，也不得用另一维度推断通过。
2. 先记录具体不会点、错误回答或失败现象，再使用当前执行卡允许的理论、文档或支持性实验定向学习。
3. 备注应保留“原回答/失败现象 -> 正确结论 -> 纠正依据”；实践原始输出仍写入声明的 `evidence/`。
4. 学习后必须重新执行原验收：理论重新闭卷口述，实践重新独立完成。重新验收前不得勾选理论通过或授予 independent。
5. 当天仍未通过时，先结束匹配计时，再生成草稿；通过项保持未勾选，填写实际完成、失败点、纠正情况和下一动作。只有用户明确确认后才保存诚实的 `partial`，且当前动作不得前进。
6. 后续通过记录不得删除或掩盖此前失败事实；复习与强化仍按理论、实践两个独立维度派生。

## 5. 计时

```powershell
python -m study_trace timer start --json
python -m study_trace timer pause --json
python -m study_trace timer resume --json
python -m study_trace timer stop --json
python -m study_trace timer status --json
```

状态机约束：

- `idle -> running -> paused -> running -> stopped/idle`；
- 运行中不能重复 start；
- 确认收尾前必须结束与当前 `action_id` 匹配的会话；旧模型同时校验 checkpoint；
- 暂停区间不计入 elapsed；
- 不把 study-assistant 的 `timeSpent` 或 `timeLog` 加到 elapsed。

## 6. 闭环合同

`phase2-t0-01` 的任务能力记录写为 `done` 前必须全部满足：

1. 与当前 `action_id` 匹配的计时会话已经结束；
2. 理论题或闭卷口述明确纠正并通过；
3. 实践动作真实完成，任务声明的 verifier 退出码为 0；
4. `task-evidence-v2` 证明必需产物与 Git blob 一致、任务证据非空且人工字段完整；
5. 用户审阅草稿并明确确认保存。

满足上述条件后才可写入 `authority: confirmed_closeout_v2`；是否独立还取决于 `support_level` 和 `generative_help_used`，不能由 AI 或 Web 注入。

`phase2-t0-02` 及后续 `checkpoint-closure-v1` 任务继续使用 `green-evidence-v1` 和 `confirmed_closeout_v1`：当前检查点闭环但任务未完成时 outcome 保持 `partial`，最后一个检查点完成后才可为 `done`。Green 只接受 `C:\VMs\Shared\work` 内 `evidence/` 目录或明确命名为 evidence 的非空文件。源码、目录存在、mtime 或模型描述都不算 Green。阶段推进始终人工确认。

`confirmed_closeout_v2` 通过后，理论与实践维度分别按 1 / 3 / 7 / 14 / 30 天自适应复习；失败只强化对应维度。没有每周检查点配额，复习队列也不改变历史完成事实。

## 7. 半自动 AI 收尾

CLI：

```powershell
python -m study_trace closeout prepare
python -m study_trace closeout prepare --no-ai
python -m study_trace closeout save --draft <path> --confirm ...
```

AI 配置读取 `C:\.a\study-assistant\server\.env` 的 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL`，可由 `STUDY_TRACE_AI_*` 覆盖。不得打印、记录或上传 API key。

模型只接收最小白名单：

- 当前 task/action 的 ID、标题、目标和指导来源；
- 对应理论主题的完成布尔值、已答题数和理论分钟数；
- 匹配的 study_trace 计时会话；
- 当前任务 outputs 的文件元数据；
- evidence/、Markdown、文本和日志文件最多 4000 字符片段。

模型只能生成草稿和问题，不能直接写主数据、完成理论主题、推进阶段或声明用户独立掌握。调用失败时退回本地固定问题，不中断收尾。

## 8. Joplin

只使用 Data API。禁止直写 SQLite 或覆盖整篇笔记。

- token 来源：环境变量 `JOPLIN_TOKEN`，或共享 `.env`；
- 标题：`[task-id] 任务标题`；
- 可获取或创建任务笔记；
- 只有确认后的收尾内容可以追加；
- Joplin 不可用时如实提示，但不得阻止实践记录。

代码耦合文档保留在 Git 仓库，原始输出保留在 `evidence/`，个人理解保留在 Joplin。

## 9. 记录模型

`phase2-t0-01` 新实践记录的核心字段：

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
  "outcome_summary": "实际完成内容",
  "evidence": ["C:/VMs/Shared/work/.../evidence/phase2-t0-01.txt"],
  "blocker": "",
  "next_action": "刷新领取 phase2-t0-02",
  "duration_hours": 0.5,
  "duration_source": "study_trace_timer",
  "support_level": "独立",
  "generative_help_used": false,
  "session_id": "..."
}
```

`outcome` 只接受 `done / partial / deferred / blocked`。`support_level` 只接受 `独立 / 查文档 / 与 AI 协作`。

旧数据迁移：

```powershell
python -m study_trace migrate-legacy
```

迁移会先备份，且幂等。旧文本证据只作为历史字符串保留，不自动获得 Green 可信度。

## 10. 阶段二与求职

必修：T0-T3、N1、N2、一次 TCP 状态/抓包观察。

增强且不阻塞阶段三：C 线程池、load generator、正式基准报告。

T0-01 使用任务能力试点：先运行旧成果，再闭卷解释并独立重写；只有严格构建/运行失败、无法解释关键生命周期或证据与 commit 不一致时才完整重学。T0-02 起仍按旧检查点合同执行。

必修回归和口述验收完成后，可以人工确认进入阶段三。阶段 6 只有在“阶段 2 必修任务全部完成、人工确认阶段 2 通过、单独明确激活阶段 6”三项同时成立后才开启；不要在阶段二未验收时安排低价值岗位浏览或线下奔波。

## 11. 开发验证

运行时使用 Python 3.10+ 和标准库/Tkinter。测试使用 pytest。

```powershell
python -m pytest -q
python -m compileall -q study_trace run.py
python tests\check_integration_raw.py
```

测试必须通过 `STUDY_TRACE_DATA_DIR` 或 fixture 隔离真实 `data/`、运行日志和草稿。不得打开真实 GUI 作为自动化测试副作用。

修改完成后检查：

1. 是否仍只选择首个未闭环动作？
2. 理论与实践是否保持独立？
3. Green 是否拒绝源码和时间戳？
4. 是否要求匹配且结束的计时会话？
5. AI/Joplin/主记录是否都守住确认边界？
6. 增强项是否不阻塞阶段三？
7. 是否运行全量测试、compileall 和独立集成脚本？
