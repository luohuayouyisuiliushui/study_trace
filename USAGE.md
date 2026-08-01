# study_trace 使用说明

## 1. 每天从哪里开始

唯一日常入口是 Dashboard：

```powershell
Set-Location C:\.a\study_trace
python -m study_trace
```

该命令启动或复用 `http://127.0.0.1:5280` 的本机 Web Dashboard。首次使用先运行 `windows-setup.cmd` 安装依赖并生成 `web/dist`；也可以双击 `daily_checkin.bat` 或 `windows-start.cmd`。缺少生产构建时只显示明确的构建指令，不会自动启动 Vite。

它不会临时生成一套新计划，而是读取阶段二任务图和已有闭环记录，显示系统选择的唯一当前动作。Web 直接调用 Python application services，不通过 CLI 子进程；所有记录、计时器和草稿仍保存在本机。

保留的桌面版入口为 `python -m study_trace desktop` 或 `desktop.bat`。`windows-stop.cmd` 只停止经过完整身份校验的 Web 服务，不操作计时器；关闭浏览器也不会停止服务或计时。

顶部只有三个计划输入：

| 输入 | 含义 |
|---|---|
| 精力 | `low / normal / high`，只改变当天建议，不改变任务顺序 |
| 最晚收尾 | 可选 `HH:MM`，是停止扩展并收尾的边界，不是预计用时 |
| 轨道 | `required` 必修；`enhancement` 增强 |

学习量变化时不需要重排计划。少学就把当前动作保存为未闭环并跨天；多学就闭环后点“刷新”，领取下一个动作。

权威合同固定如下：`phase2_catalog.json` 是 canonical schema v5，生成供运行时读取的 `phase2_tasks.json` runtime schema v4；study-assistant 只提供版本化理论事实。试点仅限 `phase2-t0-01` 的 `task-capability-v1`，使用 `confirmed_closeout_v2` 与 `task-evidence-v2`；`phase2-t0-02` 及后续仍使用 `checkpoint-closure-v1`。阶段退出保持 `required-tasks-v1`。系统没有每周检查点数量配额；v2 通过后理论与实践分别按 **1 / 3 / 7 / 14 / 30** 天自适应复习。最终保存与阶段推进始终需要人工确认。

## 2. 开始实践

左侧执行卡包含：

- 当前任务、统一 `action_id` 与稳定指导来源 ID；
- 只需执行的一个动作；
- 定向理论主题与小节；
- Ubuntu 路径和 Windows 共享路径；
- 产物、观察点与闭环条件；
- T0 是否为快速复验。

“打开理论”进入 study-assistant；“打开工作目录”进入 `C:\VMs\Shared\work` 下的对应目录；“打开 Joplin 笔记”通过 Data API 获取或创建任务笔记。

三个入口都由后端从当前执行卡派生。浏览器不能传入任意 URL、文件路径或 Joplin note ID，也不能修改本地 catalog、任务目录、API key、Joplin token、端口和其他配置，更不能回显凭据。

个人理解、预测和纠正写 Joplin。代码耦合的 README、设计文档留在 Git 仓库。原始命令输出、测试结果和抓包摘要写入 `evidence/`。

### 忘记、解释不出或无法独立完成时

这套流程适用于任何当前动作，不只适用于线程生命周期。以下情况都视为本次对应维度尚未通过：

- 不记得关键概念，无法闭卷解释；
- 回答含糊、解释错误，或纠正后仍不能复述；
- 看得懂旧成果，但不能独立完成实践；
- 构建、运行、测试或 verifier 失败；
- 证据与实际产物、Git commit 或观察结论不一致。

处理顺序固定如下：

1. 保留真实状态为“理论未通过”或“实践未验证”，不要确认任务完成，也不要用另一维度的结果代替本维度通过。
2. 记录首次尝试中不会、答错或失败的具体点；不要只写笼统的“不熟练”。
3. 打开当前执行卡指定的理论、文档或支持性实验，针对失败点学习和纠正。看过材料只代表已学习，不代表已经通过。
4. 在“理论备注”或任务 Joplin 笔记中保留“原回答/失败现象 -> 正确结论 -> 纠正依据”。实践原始输出继续写入声明的 `evidence/` 文件。
5. 学习后重新执行原验收：理论必须再次闭卷口述；实践必须按当前任务允许的资源重新独立完成。只有重新验收通过，状态才可改为通过。
6. 如果当天仍未通过，先结束计时，再生成收尾草稿；通过项保持未勾选，写明实际完成、失败点、纠正情况和下一动作。明确确认后保存为诚实的 `partial`，当前动作不会前进，下次继续同一动作。

一次失败是需要保留的诊断事实，不会自动变成复习通过、任务完成或阶段进度。之后真正通过时，也应在备注中保留此前的薄弱点及其纠正结果。

## 3. 计时器

Dashboard 右侧按钮：

- **启动**：为当前 `action_id` 创建会话；旧模型同时记录 checkpoint；
- **暂停**：停止累计，保留本次会话；
- **继续**：从暂停处恢复累计；
- **结束**：冻结本次总时间，之后才能确认收尾。

关闭 Dashboard 不会丢失计时状态。重新打开后可继续操作。

命令行等价操作：

```powershell
python -m study_trace timer start --json
python -m study_trace timer pause --json
python -m study_trace timer resume --json
python -m study_trace timer stop --json
python -m study_trace timer status --json
```

显式指定任务时：

```powershell
python -m study_trace timer start `
  --task phase2-t0-01 `
  --checkpoint phase2-t0-01-cp01 `
  --stop-at 22:10 `
  --json
```

`study_trace` 计时器是总专注时间的权威来源。study-assistant 的计时是理论主题明细，两者可能重叠，任何分析都不自动相加。

## 4. 半自动 AI 收尾

先结束计时，再点击“生成收尾草稿”。系统会：

1. 读取当前任务和统一动作；
2. 读取匹配的已结束计时会话；
3. 检查任务输出白名单；
4. 只对文本证据读取最多 4000 字符片段；
5. 调用共享 AI 配置，或在失败时退回本地固定问题；
6. 展示仍需你确认的问题。

T0-01 能力试点需要填写或核对：

- 实际完成内容；
- 阻塞事实；
- 下一动作；
- 完成方式 `独立 / 查文档 / 与 AI 协作`；
- 理论题或闭卷口述是否已纠正并通过；
- 预测、观察、结论，以及是否使用生成式帮助。

任务结果、证据等级、timer、Git 绑定和 evidence 路径由后端重算，Web/AI 不能提交这些受保护字段。`generative_help_used` 由用户如实确认；系统不能技术证明用户是否曾在其他设备查看答案。T0-02 及后续旧模型仍显示 `done / partial / deferred / blocked`、下一检查点和 Green 证据字段。

点“确认并保存”后还会弹出最终确认框。取消不会写主记录。

### done 的硬条件

T0-01 的 `done` 只有同时满足以下条件才成立：

1. 当前 `action_id` 对应计时已经结束；
2. 理论检查明确通过；
3. `task-evidence-v2` 的 verifier、Git blob、必需产物和任务证据全部通过；
4. 支持程度和生成式帮助事实允许授予 independent 证据等级；
5. 用户明确确认保存。

T0-02 及后续旧模型继续使用 `green-evidence-v1`：如果任务还有其他检查点，本条记录保存为任务级 `partial`，当前检查点闭环后前进到紧邻检查点；最后一个检查点完成后任务级结果才是 `done`。

## 5. CLI 收尾

生成草稿：

```powershell
python -m study_trace closeout prepare
```

不调用模型：

```powershell
python -m study_trace closeout prepare --no-ai
```

命令会返回 `draft_path` 和问题。核对后保存：

```powershell
python -m study_trace closeout save `
  --draft C:\path\to\draft.json `
  --confirm `
  --outcome done `
  --summary "严格警告构建并运行通过" `
  --blocker "无" `
  --support-level 独立 `
  --theory-gate-passed `
  --evidence C:\VMs\Shared\work\linux-net-labs\pthread-basics\evidence\run.txt
```

缺少 `--confirm`、计时未结束、理论未通过或 Green 不成立时会拒绝保存。

AI 可以检查白名单学习产物并生成草稿，但不能授予 `done`、理论通过、`confirmed_closeout_v1` 或 `confirmed_closeout_v2` 权威，也不能注入受保护证据字段。

只读核验与复验队列：

```powershell
python -m study_trace verify --format json
python -m study_trace review list --json
```

## 6. Joplin

在 Joplin 中启用 Web Clipper 服务，取得 Data API token，然后配置：

```powershell
$env:JOPLIN_TOKEN='你的 token'
```

也可把 `JOPLIN_TOKEN` 加入 `C:\.a\study-assistant\server\.env`。代码不接触 Joplin 数据库文件。

任务笔记标题格式为 `[task-id] 任务标题`。首次打开可创建模板。收尾只在记录确认后追加一段，不会覆盖已有正文。Joplin 未运行或 token 缺失时，实践、计时和主记录仍可继续。

## 7. 任务图与求职边界

阶段二任务图：`C:\.a\学习计划v7\phase2_tasks.json`

必修轨道：

- T0 快速复验；
- T1 数据竞争、mutex、TSan、死锁定位；
- T2 有界队列；
- T3 一连接一线程服务端；
- N1 阻塞/非阻塞、select/poll/epoll、TCP 状态与抓包；
- N2 分帧、Buffer、异常断连、阶段验收。

增强轨道：

- C 线程池；
- load generator；
- 正式基准报告。

增强项不阻塞阶段三。必修轨道完成后仍要跑阶段回归和口述验收，再人工确认阶段推进。阶段 6 只有在“阶段 2 必修任务全部完成、人工确认阶段 2 通过、单独明确激活阶段 6”三项同时成立后才开启；不为提前搜集低价值信息打断阶段二。

## 8. 分析命令

```powershell
python -m study_trace overview
python -m study_trace weekly
python -m study_trace monthly
python -m study_trace trends
python -m study_trace summary
python -m study_trace report
python -m study_trace plan
python -m study_trace plan-check
python -m study_trace export --format csv -o data\records.csv
```

`duration_hours` 只来自确认后的 study_trace 计时会话。旧手工记录可能缺少时长，分析时不会按 0 补齐。

## 9. 数据迁移与恢复

从旧数据模型升级一次：

```powershell
python -m study_trace migrate-legacy
```

迁移会先创建 `data/study_log.pre-legacy-migration.json`，再把旧收尾字段转换为 `outcome / outcome_summary / evidence / blocker / next_checkpoint`。命令幂等，重复运行不会重复修改。

主记录保存还会维护 `data/study_log.json.bak`。不要手工编辑 `data/summary.json`，可用 `python -m study_trace summary` 重建。

## 10. 常见问题

### Dashboard 打不开

```powershell
python -m compileall -q study_trace run.py
python run.py
```

Tkinter 缺失时需要安装带 Tk 支持的 Python。

### 计时器提示已有会话

先查看：

```powershell
python -m study_trace timer status --json
```

运行中可暂停或结束；暂停中可继续或结束。不要删除计时文件绕过状态机。

### AI 不可用

检查共享 `.env` 的 `OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL`。也可以使用 `closeout prepare --no-ai` 完成本地提问流程。

### Joplin 不可用

确认 Joplin 正在运行、Web Clipper 已启用且 token 正确。故障只影响任务笔记，不影响主记录。

### 今天学多了或少了

不调整任务序列。少了就跨天继续同一检查点；多了就闭环、刷新、领取下一项。这是任务图本身的弹性，不依赖分钟估计。
