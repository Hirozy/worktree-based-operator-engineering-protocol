# 实验管理

适用于轻量流程的状态维护与迭代实验，不引入额外角色或强制文档。

## 身份与目录

Campaign 是持续工程目标；Variant 是具体假设或实现方式；
Run 是一次执行。目录必须为 `variants/<variant-id>/runs/<run-id>/`。
同一 Variant 可多次执行；Run 固定属于一个 Variant，不能移动或改绑。
Variant 和 Run 的 ID 分别在 Campaign 内唯一。并行创建 Variant 时可加 Worker 标识与随机后缀，目录已存在则换 ID，不覆盖。
方案实质改变时新建 Variant 并记录 parent_variant；细化实现可在原方案继续。
源码起点必须明确；来源方案与性能比较对象不是同一个概念。

## 创建 Run

先确认 Campaign 处于 `active`，并创建或核实本次 Variant 的实际目录。在创建主机运行以下命令，替换示例中的方案 ID 和执行意图。

```bash
python3 "$skill_dir/scripts/update_campaign.py" "$campaign_dir" --create-run V001 verify-fp16-precision-after-tiling-fix
```

`purpose` 要让人仅凭目录名就能辨认本次执行的意图。建议按“动作－对象－关键条件”组织，例如 `benchmark-double-buffer-vs-baseline`。避免只写 `test`、`bugfix` 等笼统用途或使用难懂的缩写。详细参数和验收条件写入 `task.md`。

完整目录名 `YYYYMMDD-HHMMSS-<purpose>-<random>` 即 Run ID，例如 `20261219-101230-verify-fp16-precision-after-tiling-fix-b821`。新建目录名最长 96 个字符，时间戳、分隔符和随机后缀共占 21 个字符。`purpose` 最长 75 个字符，使用小写英文字母或数字组成的非空片段，片段间用单个短横线连接，不限词数。超长时脚本拒绝创建，Worker 应改写用途并重试，不能直接截断。

长度限制只适用于新建的 Run 目录名。已创建的 Run 即使超长，也沿用原 ID 和路径补登记或更正。完整路径还包含父目录与产物相对路径，生成深层产物时需考虑目标文件系统和工具的路径限制。

前缀与 `created_at` 取自同一时刻，使用创建主机的默认时区，精确到秒。后缀为四位随机小写十六进制字符。脚本持有 Campaign 锁时检查已有索引和各 Variant 的 Run 目录，遇到重名重新生成，独占创建目录后释放锁。

命令输出 JSON。立即在 `task.md` 记录身份和创建时间，在 `result.md` 记录 Run ID、初始状态和三个时间字段。向产物生成进程传递绝对路径 `run_directory`。索引使用相对路径 `result_path`。命令只分配目录，不预填任务、结果或索引。复用已有 Run 时直接使用其原始 ID 和路径，不再次调用创建命令。

## 记录时间

Worker 在 `result.md` 随状态更新三个时间字段。采用事件发生时主机默认时区的 ISO 8601 时间，保留 UTC 偏移。开始和结束时可执行下列命令取时。跨时区和夏令时切换时按带偏移的时间比较，不能仅按目录名判断先后。

```python
from datetime import datetime, timezone
print(datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"))
```

| 事件 | `created_at` | `started_at` | `finished_at` |
|---|---|---|---|
| 创建目录，进入 `pending` | 创建命令返回值 | `null` | `null` |
| 首次进入 `running` | 保留 | 实际开始时间 | `null` |
| 执行结束，含失败或取消 | 保留 | 保留 | 实际结束时间 |
| 启动前失败或取消 | 保留 | `null` | 实际结束时间 |

已知时间按创建、开始、结束的顺序排列，允许同秒发生。`completed` 要有完整的三个时间。中断恢复时只补录有证据的时刻。若创建时间或结束时间无法确认（例如缺失时区偏移），核实归属后按实际情况记录为 `failed` 或 `cancelled`，未知时间保留 `null`，在 `note` 和结果中说明原因。不能用补登记时间或目录修改时间代替。

更正结论和重试同步不重置时间，也不能将终态恢复为活动状态。旧 Run 保留目录、索引和决策中的原 ID，缺少时间字段时无需补造。补录旧记录时沿用其原始字段。

## 索引

campaign.json 使用 lightweight-1 版本。
顶层包含 campaign_id、objective、status、decisions、variants、runs。
模板初始数组为空；以下是数组元素的字段约定，而非必须预生成的对象。

- Variant：id、name、parent_variant（可为 null）、status、selected_commit（可为 null）。
- Run：id、variant_id、task_type、worker（可选，记录实际执行者）、worktree、base_commit、
  target_commit（无固定验证或审查提交时为 null）、status、created_at、started_at、finished_at、result_path、outcome、note。
- Campaign decisions：每条含 at、variant_id、run_ids、conclusion、reason、commit（可为 null）。
  variant_id 标识决策对象；run_ids 可引用不同方案的执行以支持比较。

result_path 相对 Campaign，必须为 variants/<variant_id>/runs/<id>/result.md。
Run 状态来自 result.md；Worker 结束后直接登记自己的记录，补漏时核对实际文件，不仅依赖旧索引。
索引中的 `worktree` 始终填写任务工作树的真实绝对路径，仅产物分析可为 `null`。同一 Run 可使用多个临时工作树，在 `result.md` 逐一记录实际路径、用途、源码状态、证据和清理情况，保留索引中的原路径。

[源码验证](benchmarking.md)的专用 Run 按下表登记。复用活动 Run 做附加验证时，保留原有起点和固定目标，在 `task.md` 和 `result.md` 中分别记录本次验证的输入和实际源码。每项结论只适用于对应的待测版本。

| 验证方式 | `base_commit` | `target_commit` | Run 文档中保留的来源 |
|---|---|---|---|
| 直接验证另一分支的完整版本 | 检出的完整 SHA | 同一 SHA | 分支名及解析出的 SHA |
| 在新分支上 cherry-pick | 新分支起点 | 生成的验证提交，未生成时为 `null` | 来源提交、新分支和冲突处理记录 |
| 取指定路径或应用补丁后验证未提交源码 | 应用前的基础提交 | `null` | 来源提交或补丁、范围、可恢复差异及必要未跟踪源码 |

outcome 由 Worker 根据本 Run 的证据记录为 passed、failed、inconclusive 或 null，不代表方案接受或独立审计。
不从执行状态推导；pending 时为 null，未执行验证时仍为 null。
同步终态前须保存 result.md。若进程在写结果前中断，接管者先记录中断原因和现有证据，再同步。
同一个 Run 仅存一条完整记录，decisions 的 run_ids 只引用，不复制 Run 状态。
所有方案和执行引用必须存在；决策中的 commit 必须与支持该结论的证据对应。
新增 Run 前检查身份唯一、目录归属与源码起点；决策必须引用实际 Run。
重新测量时创建新 Run。
比较可在 reason 中引用旧证据及其环境限制。

## 最小状态

| 对象 | 状态 |
|---|---|
| Campaign | active / paused / completed / cancelled |
| Variant | exploring / accepted / rejected / superseded |
| Run | pending / running / completed / failed / cancelled |

Run：pending 可转 running、failed 或 cancelled；running 可转任一终态，由 Worker 更新 result.md 的状态字段。
测试失败但执行流程正常结束时可以记为 completed，outcome 为 failed。
没有证据时 outcome 不得为 passed。失败、中断原因及尚存进程必须如实记录。
Variant 的 accepted 绑定 selected_commit 与明确证据。新 commit 不继承旧验证；
重新探索时保留历史决策，将当前状态设 exploring，selected_commit 清空。
被拒方案在后续重试可恢复 exploring，但保留原拒绝决定。
superseded 的原因与替代方案记入决策，旧证据不能删除。
结束 Campaign 前协调停止新执行，核实实际 Run 均结束并汇总索引、记录最终决策，不能仅凭旧索引判断。
暂停不是终止进程；仍运行的 Run 必须明确记录，不能清理其工作树。

## 写入与恢复

创建 Run 目录和写入索引都通过 [update_campaign.py](../scripts/update_campaign.py)（Python 3.8+）。首次在已确认的 Campaign 目录执行 `python3 "$skill_dir/scripts/update_campaign.py" "$campaign_dir" --init "$objective"`，已有索引时停止并提示核实。
脚本通过 `O_CREAT | O_EXCL` 独占创建共享 Campaign 下的普通文件 `.campaign.json.lock`。更新索引时，调用者获锁后读取最新索引、合并变更、同步临时文件并原子替换索引，最后删除锁文件。并发调用默认等锁释放。
Worker 核对状态与证据，先保存 `result.md`，再从标准输入提交本次变更。下例首次登记方案及其 Run。将示例中的身份、路径、时间、状态和结论换成实际记录。`+08:00` 仅表示示例主机当时的偏移。方案已登记时，只需提交 `run`。

```bash
python3 "$skill_dir/scripts/update_campaign.py" "$campaign_dir" <<'JSON'
{"run": {
  "id": "20261219-101230-verify-fp16-precision-after-tiling-fix-b821", "variant_id": "V001", "task_type": "test",
  "worktree": "<absolute-worktree-path>", "base_commit": "<full-sha>",
  "created_at": "2026-12-19T10:12:30+08:00",
  "started_at": "2026-12-19T10:12:42+08:00",
  "finished_at": "2026-12-19T10:14:35+08:00",
  "status": "completed", "outcome": "passed",
  "result_path": "variants/V001/runs/20261219-101230-verify-fp16-precision-after-tiling-fix-b821/result.md"
}, "variant": {"id": "V001", "name": "<actual-name>", "status": "exploring"}}
JSON
```

填入实际状态和验证结论。有固定验证目标或补充说明时可传 target_commit 或 note。首次登记方案时，依据已有 proposal.md 提供 variant。
同一次更新可包含 campaign、variant、run、decision 中的任意组合。仅暂停专题时，输入 `{"campaign":{"status":"paused"}}` 即可。
脚本按字段合并 campaign，按 id 合并 variant 和 run，追加 decision 并跳过相同决策。已登记的 Run 不得改绑方案或结果路径，也不能覆盖已有的非空时间。其他可变字段并发修改时，以后一次持锁写入的值为准。
Agent 根据证据更正已有 Run 时，先更新 result.md，再提交 Run ID 和变化的字段，例如 `{"run":{"id":"20261219-101230-verify-fp16-precision-after-tiling-fix-b821","outcome":"failed"}}`。省略的字段保留原值。
需要限制等待时可指定 `--lock-timeout 秒数`。该值只限制等锁重试，NFS hard 挂载的文件操作本身可能阻塞更久。
NFS 上所有写入者须访问同一共享 Campaign，挂载需支持跨客户端独占创建、close-to-open 一致性及同目录原子替换。
网络错误后先核对最新索引和实际目录。创建命令返回不明时核实目录归属，避免重复创建或误认他人的 Run。仅重试仍需写入的变更。
进程崩溃可能留下锁文件。清理前先确认各主机对该 Campaign 的写入和等待进程均已停止。共享存储语义不满足上述条件时，保留 Run 证据并报告待同步。
Worker 可按具体任务创建方案与 Run，维护自己创建的 proposal 和 Run；已有方案说明保持唯一写入者。
Campaign decisions 追加记录，不覆盖旧决策；README 只概述当前结论并链接证据。
恢复时读取索引、目标方案与相关结果，核对 Git 和进程实际情况；
不能根据旧 running 状态判定仍存活，也不能据文件存在就宣称成功。
崩溃后确认原写入者和进程停止，根据现有证据在 result 中记录实际状态、中断原因与记录者，再同步索引。
清理前核对代码可恢复、证据存在及生产进程已停止，不仅检查 Git 工作区干净。

## 文档与例外

proposal.md 集中记录假设、计划、实现变化及有用发现。
决策记录在索引，原始证据在 Run，避免重复抄写。
baseline 仅在有实际比较对象时创建；reference、对比表和最终报告按内容需要增加。
普通查看与问答不建 Run；需持久保存的专题准备与汇总结论由 Coordinator 写入已有 README，不制造“汇总方案”或同级 runs 目录。
已有实验记录不删除或自动迁移；发现不匹配的索引格式或布局时报告，
由用户选择显式迁移或新建专题并引用已有证据，禁止猜测和重写历史状态。
