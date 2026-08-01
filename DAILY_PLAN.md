# 阶段二每日执行卡

## 确定性来源

- `C:\.a\学习计划v7\phase2_catalog.json`：人工审查的 canonical schema v5；
- `C:\.a\学习计划v7\phase2_tasks.json`：生成的 runtime schema v4，提供顺序、执行模型、理论映射、产物和验收；
- `study_trace`：已确认的实践动作、总计时和收尾事实；
- `study-assistant`：独立的理论、练习、理论计时和薄弱点数据。

每日任务不是 AI 临时生成。执行卡永远选择指定轨道中的首个未闭环动作。

试点仅限 `phase2-t0-01` 的 `task-capability-v1`，使用一个任务级证据包；`phase2-t0-02` 及后续仍为 `checkpoint-closure-v1`。阶段退出保持 `required-tasks-v1`。v2 独立通过后，理论与实践分别按 1 / 3 / 7 / 14 / 30 天自适应复习；不设置每周 checkpoint 数量配额。

## 开始

```powershell
Set-Location C:\.a\study_trace
python -m study_trace daily-plan --readiness normal --stop-at 22:10
```

参数：

```text
--readiness low|normal|high   当天精力，只改变弹性建议
--stop-at HH:MM              最晚收尾边界，不是预计时长
--track required|enhancement 必修或增强轨道
--task phase2-...            人工纠正时显式指定任务
--format markdown|json       人读或工具读取
```

精力低可以让同一动作跨天；精力高也先闭环当前动作，刷新后再领取下一项。

## 计时

```powershell
python -m study_trace timer start --json
python -m study_trace timer pause --json
python -m study_trace timer resume --json
python -m study_trace timer stop --json
python -m study_trace timer status --json
```

总时间只采用此计时器。study-assistant 时间作为理论明细单独显示，不相加。

## 收尾

```powershell
python -m study_trace closeout prepare
```

AI 只读取当前任务白名单中的文件，输出可编辑草稿和待确认问题。没有 AI 配置或请求失败时自动退回本地问题。

T0-01 的任务级 `done` 需要：

1. 匹配当前 `action_id` 的计时会话已结束；
2. 理论题或闭卷口述已纠正并通过；
3. 独立实践已完成；
4. `task-evidence-v2` 的 verifier、Git blob、必需产物和任务证据通过；
5. 用户明确确认保存。

T0-02 起的旧模型继续逐检查点使用 `green-evidence-v1`。源码或文件时间戳不算证据。未完成时如实保存结果，下一次仍从首个未闭环动作继续。

## 轨道

必修：T0-T3、N1、N2、TCP 状态与抓包观察。

增强：C 线程池、load generator、正式基准报告。增强不阻塞阶段三。

阶段 6 只有在“阶段 2 必修任务全部完成、人工确认阶段 2 通过、单独明确激活阶段 6”三项同时成立后才开启；执行卡不会自动切换阶段或开启投递。
