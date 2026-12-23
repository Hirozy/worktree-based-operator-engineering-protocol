---
name: worktree-based-operator-engineering-protocol
description: "仅用于华为昇腾硬件或 CANN 软件栈的算子开发、优化、移植、重构、验证、基准测试或审计。通过 Coordinator 与 Worker 两类职责、隔离 Git worktree 和持久化 Campaign/Variant/Run 实验记录协调多 Agent。禁止用于普通软件开发、非算子任务或仅面向非昇腾后端的任务。"
---

# 基于 Worktree 的昇腾算子工程

默认采用轻量流程：隔离代码、明确任务、保存证据、更新实验状态。
不要为了符合协议生成空目录、重复报告或尚未发生阶段的占位文件。

## 适用范围

仅处理明确面向昇腾硬件或 CANN 的算子工程，包括新算子开发与已有实现优化。
后端不明确时先确认；不将本 Skill 用作通用 worktree 管理工具。
遵守用户授权和仓库说明；Skill 不授予自动提交、推送、合并或删除权限。
只询问缺失或冲突的信息；范围与实际情况未变时沿用用户明确选择，仍核实状态，不将沉默或目录存在视为授权。

## 启动时识别位置与角色

先按 [目录识别](references/directory-context.md) 用 Git 元数据识别当前位置，再选择职责。
在已注册的任务或临时 worktree 内（包括子目录），自动作为 Worker，回到该工作树根目录并核实归属。
缺少任务文件或 Campaign 时仍保持 Worker 身份，不自行新建任务工作树或 Campaign，也不重建实验。
在已确认的项目容器或主仓库中默认作为 Coordinator；位置未知或有歧义时先询问，不修改文件。
用户明确指定的职责优先，但不会自动授予共享文件、其他工作区或 Git 操作的权限。
上层目录说明仅在用户要求时按 `templates/project-context.md` 提供，不作为 Worker 启动依赖。
禁止为了 Worker 启动创建或修改项目的 `AGENTS.md`、`CLAUDE.md` 等原生指令文件。
Coordinator 输出启动提示，由用户手动注入；目录角色识别在读取本 Skill 后生效，不保证空白会话自动加载。

## 两类职责

| 职责 | 工作 |
|---|---|
| Coordinator | 明确目标和依赖，准备 Campaign 与任务工作树，核验、汇总共享索引、组织集成和清理 |
| Worker | 按具体任务创建 Variant/Run，按需创建临时工作树，实现、验证、保存证据，并直接同步自己的索引记录 |

实现、测试、审计、集成是任务类型，不是额外角色。
Coordinator 同时负责汇总，不为维护文档单独启动 Agent。
简单串行任务可由明确承担编排职责的 Agent 兼任；任务 worktree 内默认只作为 Worker。
一个 Worker 可在一个 Run 内实现、测试和测量，不按步骤强制拆 Run。
需要独立审计时由另一个 Worker 执行；自测不能标为独立审计。
创建和更新 `campaign.json` 都必须调用 [统一更新脚本](scripts/update_campaign.py)。脚本独占创建同目录的 `.campaign.json.lock` 文件，其他写入者默认等待锁释放，再读取和合并最新索引。每份方案说明仍保持唯一写入者。

## 核心约束

- 并行修改代码的 Worker 各有独立工作区。代码操作在分配的任务工作树或本次 Run 自建的临时工作树根目录执行。
- Worktree 是代码位置，Run 是执行历史；一个 worktree 可顺序承载多个 Run。
- 持久产物存放在 worktree 外的项目级 `agent-artifacts/`，不能仅存在于聊天中。
- Run 属于具体 Variant；不得将方案 Run 放到 Campaign 下与 variants 同级。
- 保留每次执行的原始证据，包括失败、中断和被拒绝方案的记录。
- 结果绑定准确源码状态；未提交时记录基础 commit 并保存可恢复补丁及必要未跟踪源码。
- 执行完成、验证通过、方案接受是不同结论，不能相互替代。
- 删除工作树前，确认生产进程已停止，代码和必需证据可恢复，且有清理授权。
- 不记录密钥、凭据或未脱敏的敏感环境信息。

## 先选择工作方式

1. 检查已有任务说明、Git 状态、工作区占用及用户约定，不重写已有明确计划。
2. 已有合适的隔离 worktree 就复用；确认属于目标仓库且无其他活跃写入者。
3. 需要创建时，按下方项目级布局选择原生能力、已有工具或 Git。
4. 从明确源码起点创建，不猜测默认分支，不要求主目录名为 `repo`。
5. 原生工作区由宿主管理，不重复创建或移动；路径例外按下方项目级布局处理。
6. 隔离失败时报告阻塞，不退回多人共享的可写 checkout。
7. 单 Agent 简单任务不必另起 Coordinator；是否建立 Run 按下方记录范围判断。

并行前声明模式：
- 分工：不同子任务，按依赖顺序集成。
- 竞争：同一目标的多个方案，验证比较后选择，不全部合并。
- 验证：检查指定源码状态，不擅自修改被审查实现。

### Worker 在任务内验证源码

用户未限定工作方式时，Worker 可在授权范围内自行选择切换到指定版本、新建本地验证分支或创建临时工作树，无需 Coordinator 逐次分配。按任务要求验证其他分支的完整版本、取指定文件或目录，或应用指定变更后验证。用户要求新建分支并 `cherry-pick` 时可执行这次本地提交。仅要求验证某个 commit 时，直接验证该版本。

按[源码验证步骤](references/benchmarking.md)保护原有修改和 `.agent-artifacts` 链接。一个活动 Run 可在已确认的 `worktrees_root` 下使用多个独占的临时工作树。沿用原 Campaign、Variant 和 Run，直接传递绝对产物路径，不新建专题、不补链接。将每个临时工作树的实际路径、用途、源码状态和清理情况记入本次 `result.md`。

## 项目级布局（创建前必须确认）

```text
<project-container>/
├── <primary-repository-name>/    # primary Git checkout
├── worktrees/
│   ├── .ignore                   # shared search rules
│   ├── <task-worktree>/
│   │   └── .agent-artifacts -> ../../agent-artifacts/campaigns/<campaign>/
│   └── tmp-<purpose>-<run-tag>-<random>/  # optional, one or more per Run
└── agent-artifacts/              # persistent artifacts
```

主仓库、`worktrees/`、`agent-artifacts/` 必须是同一父目录下的三个不同目录。
禁止在主仓库内部创建后两者，也禁止将主仓库本身当成 project-container。
Coordinator 在分配实验产物、创建或复用任务工作树时执行以下检查。

1. 按 [目录识别](references/directory-context.md) 确定实际主工作树，以其父目录定位项目容器，不以当前 linked worktree 或 cwd 定位。
2. 解析真实路径：`project_container = parent(primary_repository)`；
   `worktrees_root = project_container/worktrees`；
   `artifact_root = project_container/agent-artifacts`。不硬编码主仓库名为 repo。
3. 检查父目录写权限、已有目录/符号链接及其他项目占用。确认安全后复用或创建两个平级目录，
   包括复用既有工作树时保留 `worktrees/` 入口；这是项目基础布局，不是预建空实验骨架。
4. 创建或复用任务工作树时，Coordinator 默认在本项目专用的公共父目录维护 `worktrees/.ignore`，跳过 Campaign 时也执行。
   核实 `worktrees_root` 在所有 Git 工作树外。以当前 `SKILL.md` 所在目录为 `skill_dir`，运行 `python3 "$skill_dir/scripts/ensure_worktree_ignore.py" "$worktrees_root"`。
   [脚本](scripts/ensure_worktree_ignore.py)保留原文，只补齐 `!/*/.agent-artifacts/` 和 `!/*/.agent-artifacts/**`，供 Codex CLI 通过 `@.agent-artifacts/` 搜索专题内的文件。
   规则匹配每个直接子目录下的 `.agent-artifacts/`。与其他项目共用该目录或任务工作树不在这一层时跳过配置。跳过或脚本失败时报告补全限制，不改写其他父目录或工作树内的规则。
   Worker 不维护此文件。搜索结果不决定任务归属、写入权限或 Run 路径。
5. 新任务工作树放在 `worktrees_root/<task-worktree>`，从明确 commit 创建；
   创建后检查真实路径仍符合该位置，artifact_root 不位于任何代码工作树内。
6. 返回实际主仓库、project_container、worktrees_root、artifact_root、任务工作树的绝对路径，
   核实两个根目录存在且与主仓库平级，再报告准备完成。

权限不足、裸仓库、多仓库共用父目录、同名路径冲突或宿主固定位置无法满足布局时，
沿用已确认且仍适用的例外，否则报告冲突并取得用户明确布局选择；禁止静默退回主仓库内创建。
已有 Campaign 时将实际路径与例外记入其 README，后续核实状态，不重复申请；不为记录布局额外创建文件。
发现旧产物放错位置时不自动移动、删除或重定向链接，先给出迁移方案并确认没有活跃写入者。

## 新建任务工作树的默认 Campaign

本节仅适用于 Coordinator 创建或复用任务工作树。用户未表达创建任务工作树的意图时，先确认是否需要创建。任务工作树创建成功后，Coordinator 默认创建同名 Campaign 并链接，无需另行询问。
用户明确跳过 Campaign 时，仍按项目级布局准备工作树和公共搜索规则，不创建专题或链接。用户指定复用已有 Campaign 时，核实后直接链接到指定专题。

- 以实际工作树目录名为 campaign_id。同名 Campaign 已存在时保留其内容，未指定复用则先询问，再建立链接。
- 新建专题时创建 `artifact_root/campaigns/<worktree-name>/` 目录，用脚本的 `--init` 初始化索引并填写 README.md，不预建 Variant、Run。
- 将 `<worktree>/.agent-artifacts` 链接到选定的 Campaign，核实真实目标及仓库本地忽略规则。
- 链接已存在且目标一致时复用；目标不同或入口为真实目录/文件时，报告冲突，不覆盖或重定向。
  历史映射调整须另行授权且确认旧 Worker 与产物生成进程已停止。

在 `.agent-artifacts/README.md` 的“工作树用途”节记录工作树名称、绝对路径和用户说明的用途。新专题的 `campaign.json.objective` 同步记录目标。
用途未知时向用户补问。新专题先以“待确认”完成初始化，再询问用途和目标，收到答复后回填。已有明确用途时不重复问。
复用 Campaign 时只补充工作树用途，不擅自改写专题总目标。用户跳过 Campaign 时，用途仅在回复中说明，明确尚未落盘。

只请求创建时，准备好工作区后即可交付。
复用已有工作树时沿用明确分配的 Campaign，不重复创建；未分配时先确认，再开始实验。

## 持久目录

```text
agent-artifacts/
└── campaigns/<campaign>/
    ├── campaign.json
    ├── README.md
    ├── baseline/                       # when applicable
    └── variants/
        └── V001/
            ├── proposal.md
            └── runs/20261219-101230-verify-fp16-precision-after-tiling-fix-b821/
                ├── task.md
                ├── result.md
                └── ...                 # logs, tests, measurements, patches
```

Campaign 中只创建当前需要的目录。开始单方案实验时使用一个 Campaign、一个 Variant。
沿用已有专题，不因换 Agent 或重开会话重复创建。
Campaign 内 Variant ID 唯一；同一方案持续迭代时保持身份。
每个 Run 固定归属一个 Variant。多次迭代以独立 Run 记录。
新 Run 按[实验管理](references/experiments.md)调用 `python3 "$skill_dir/scripts/update_campaign.py" "$campaign_dir" --create-run <variant-id> <purpose>` 创建。完整目录名 `YYYYMMDD-HHMMSS-<purpose>-<random>` 即 Run ID，最长 96 个字符。时间前缀取创建主机默认时区的本地时间。
`purpose` 最长 75 个字符，应让人从目录名看出本次执行的动作、对象和关键条件。超长时改写用途，保留区分实验的关键信息。原有 Run 不改名，复用时不重新生成 ID。
浏览代码、解释已有结果、普通问答无需 Run，也不要求先创建 Campaign。
实际修改实现、执行测试或测量、正式审计需要 Run；同一任务的调试和验证复用活动 Run，不按命令拆分。
有价值的方案分析可由原写入者记入已有 proposal；不为普通交流生成空方案、任务或报告。

新建 Campaign 时，任务工作树的链接关系如下。
`<worktree>/.agent-artifacts -> <project-container>/agent-artifacts/campaigns/<worktree-name>/`。
入口指向 Campaign 根目录，不是项目产物根目录、Variant 或 Run；历史链接不自动迁移或重定向。
例如任务文件通过 `.agent-artifacts/variants/V001/runs/<run-id>/task.md` 访问。
公共搜索规则不替代 Git 忽略。通过 Git 元数据解析仓库本地 `info/exclude`，幂等加入 `/.agent-artifacts`，在任务工作树根目录用 `git check-ignore -v -- .agent-artifacts` 验证。
不为此修改仓库的 `.gitignore`、工作树内的 `.ignore` 或 Git、Codex 全局配置。不覆盖真实目录或已跟踪入口，冲突时先报告。
无法使用链接时直接传绝对路径。链接只是访问入口，不是权限或任务发现机制。
任务明确给出绝对 Run 路径，并将其传给产出证据的子进程；不通过 cwd 或 latest 推导。

## 任务与启动

每个 Run 使用 `templates/task.md`，填入真实值，删去不适用的可选项。
它是具体执行的持久记录，包含目标、范围、身份、路径、源码起点、必要输入及验收要求，不是启动前置条件。
已有计划可在 task.md 中引用其持久位置。

新 Agent 不继承主 Agent 的上下文。采用手动注入：Coordinator 输出准确的启动目录，
并按 `templates/worker-prompt.md` 渲染一段可直接复制的提示词，由用户启动 Agent 后粘贴。
提示只包含 Worker 身份、工作树目录、SKILL.md 路径及任务处理规则，不包含 task.md 路径。
验证 Skill 路径是目标 Worker 环境中可访问的实际路径，不照搬 Coordinator 本机路径。
工作树或 Skill 路径无法确认时先补齐，不输出含占位符的启动提示；无需预先分配任务、Variant 或 Run。
Worker 读取已有 Campaign README；用户已给出具体任务（含与启动提示一同提供）时核实条件后执行，否则报告就绪并等待。
工作方向不是执行授权；不主动实现、测量或扫描“最新”任务。没有 Campaign 时也可加载 Skill 并等待任务。
就绪不代表某个 Run 已开始；已有 Run 保持 pending，实际执行检查通过后才更新 running。
不自动启动 Agent，不修改项目原生指令或全局配置，不依赖环境变量、上层说明或空白会话自动加载。
收到具体任务先判断是否需要 Run；需要时在已确认且 active 的 Campaign 内按需创建 Variant/Run，记录 task.md 后执行，无需逐次分配。
已有方案可复用，但不接管其他 Worker 的方案说明或 Run；身份不清或存在写入冲突时才询问。
Worker 先保存 result.md，再按 [实验管理](references/experiments.md) 调用统一脚本持锁同步 campaign.json 中自己的 Run，不等待 Coordinator。

## 执行与交接

1. Coordinator 核实项目布局，创建或复用工作区；按用户已有选择处理 Campaign，仅补问缺失信息。
2. Coordinator 给出启动目录与提示词，用户手动注入；Worker 加载上下文，有具体任务则继续，否则报告就绪并等待。
3. 无需 Run 的请求直接处理并结束。需要时创建或复用活动 Run，填写 `task.md`，在 `result.md` 记录状态及 `created_at`、`started_at`、`finished_at`。各事件使用发生时所在主机的本地时间，保留 UTC 偏移。
4. 测试与测量尽量直接输出到外部 Run；临时文件可留工作区，但交接前收集必需证据。
5. Worker 在 result 中记录源码状态、命令、结论、证据路径、失败及未执行项。
6. Worker 在 Run 结束后把实际状态和三个时间字段同步到 `campaign.json`，不把同步时间当成结束时间。Coordinator 另行组织比较与决策。
7. 有授权时集成选定结果，针对集成后的源码重新验证，再按条件清理。

活跃 Run 中的调试和补充不强制拆分；已结束后的重试、新测量或独立审查新建 Run。
Agent 根据原始证据判断是否更正同一次执行的结果，更新该 Run 的 result.md 后同步索引。
任务范围实质变化时结束旧执行并创建新 Run；不暗改正在执行的任务。
Worker 崩溃时保留部分证据，确认进程停止后由 Coordinator 在 result 追加中断状态与记录者，不补写验证结论。

## 实验状态

Run 的执行状态以 result.md 为准；Worker 结束后直接同步索引，失败时保留结果并明确报告待同步。
使用 `templates/campaign.json` 的结构，按需填充，禁止创建示例中的虚构执行。
Campaign、Variant、Run 的关联与状态规则见 [实验管理](references/experiments.md)。

## 按需参考

| 需要 | 读取 |
|---|---|
| 新建或恢复实验、方案比较、维护状态 | [experiments.md](references/experiments.md) |
| 源码验证、临时工作树、正确性验证、baseline、benchmark、profiling | [benchmarking.md](references/benchmarking.md) |

独立审查作为 Worker 任务执行，仍使用 task.md、result.md 和原始证据。
references 是按问题读取的知识，不是每个 Worker 的必读清单。
