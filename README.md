# Worktree-Based Operator Engineering Protocol

面向华为昇腾算子工程的轻量多 Agent 协作 Skill：隔离代码工作区，持久保存实验产物，支持多 Variant、多次执行与状态追踪。

## 默认工作方式

- 只有 Coordinator 与 Worker 两类职责；实现、测试、benchmark、审查是任务类型。
- 优先复用合适的隔离工作区，不重复管理宿主创建的 worktree。
- 每个 Campaign 一个状态索引，每个 Variant 一份方案说明，每个 Run 两份交接文档。
- 同一 Worker 可完成实现、自测和测量；不为每一步新建角色或执行。
- 普通查看与问答不建 Run；实际修改实现、执行测试或测量、正式审计才建立执行记录。
- 产物位于 worktree 外，失败和中断证据同样保留，清理工作树不会清理实验历史。
- 仅用于昇腾硬件或 CANN 算子工程，不用于通用软件开发或仅面向其他后端的任务。

## 目录

默认将 `worktrees/`、`agent-artifacts/` 与实际主仓库平级放置。
布局检查和路径例外见 [SKILL.md](SKILL.md)。

### 从 Codex CLI 引用产物

Coordinator 新建或复用任务工作树时，默认用[维护脚本](scripts/ensure_worktree_ignore.py)在项目专用的 `worktrees/.ignore` 中补齐以下两行。已有内容保留，跳过 Campaign 时也维护这份公共文件。

```gitignore
!/*/.agent-artifacts/
!/*/.agent-artifacts/**
```

在 `worktrees/<task-worktree>/` 中，可用 `@.agent-artifacts/` 搜索已链接 Campaign 的文件，包括被 Git 忽略的日志。支持 `.ignore` 并跟随软链接的其他搜索工具也可能列出这些文件。
Git 仍通过仓库本地 `info/exclude` 忽略 `/.agent-artifacts`。无需改动工作树里的 `.ignore`、`.gitignore` 或全局配置。
Worker 无需维护公共规则。补全不可用时，仍可按已确认的绝对路径访问产物。

### Campaign 与 Run

产物根目录内部：

```text
agent-artifacts/
└── campaigns/<campaign>/
    ├── campaign.json
    ├── README.md
    ├── baseline/                   # when applicable
    └── variants/V001/
        ├── proposal.md
        └── runs/20261219-101230-verify-fp16-precision-after-tiling-fix-b821/
            ├── task.md
            ├── result.md
            └── ...                 # tests, logs, measurements
```

新 Run 目录名采用 `YYYYMMDD-HHMMSS-<purpose>-<random>`，完整名称就是 Run ID，最长 96 个字符。`purpose` 最长 75 个字符，建议写清动作、对象和关键条件。示例中的 Run 在创建主机的本地时间 2026 年 12 月 19 日 10:12:30 创建，用于验证 tiling 修复后的 FP16 精度。旧目录、ID 和引用保持原样。

Worker 在已确认的 Variant 下创建 Run 时运行以下命令。它会分配唯一目录，返回 ID、绝对目录、相对结果路径和创建时间。

```bash
python3 "$skill_dir/scripts/update_campaign.py" "$campaign_dir" --create-run V001 verify-fp16-precision-after-tiling-fix
```

Worker 在 `result.md` 记录 `created_at`、`started_at` 和 `finished_at`，结束后连同结果同步至 `campaign.json`。时间采用事件发生时主机的默认时区，包含 UTC 偏移。跨时区比较时使用完整时间字段。

创建和更新 `campaign.json` 都通过 `scripts/update_campaign.py`。脚本用同目录的 `.campaign.json.lock` 文件串行写入，获锁后读取最新索引、合并并原子替换。NFS 条件与异常恢复见 [实验管理](references/experiments.md)。
同一 Variant 可多次执行。Agent 可根据证据更正原 Run 的结果，重新测量时创建新 Run。

Coordinator 创建任务工作树后，默认在 `agent-artifacts/campaigns/<worktree-name>/` 创建同名 Campaign，
初始化 `campaign.json` 和 `README.md`，并将工作树内的 `.agent-artifacts` 链接到该专题。
用户可明确要求跳过 Campaign 或指定复用已有专题。遇到同名专题且未指定复用时，先询问再链接。
用途已知时直接记录在专题 README 的“工作树用途”节，新专题同时填写 `campaign.json.objective`。新专题用途未知时先按“待确认”初始化，再询问并回填。
任务给出绝对产物路径，Git 忽略只配置在仓库本地。
迁移已有实验产物或调整链接前须取得明确授权。

## 安装

从 GitHub 安装：

```bash
npx skills add https://github.com/Hirozy/worktree-based-operator-engineering-protocol
```

从 GitCode 安装：

```bash
npx skills add https://gitcode.com/Hirozy/worktree-based-operator-engineering-protocol.git
```

## 使用

Agent 启动时先用 Git 元数据识别位置：在任务 worktree（包括子目录）默认作为 Worker，
在主仓库或已确认的项目容器默认作为 Coordinator。Worker 无具体任务时等待，不自动转为编排者。
用户明确要求时，Coordinator 根据 templates/project-context.md 在主仓库上层生成项目 AGENTS.md，
简述主仓库、worktrees、agent-artifacts 的作用；保留已有说明，共享父目录需先确认作用范围。
上层说明仅解释布局，不作为启动依赖；不为注入 Worker 身份修改项目自带的指令文件。

在支持 Agent Skills 的工具中调用：

```text
$worktree-based-operator-engineering-protocol
```

描述目标、昇腾后端、约束及是否需要并行比较。例如：

> 比较这个昇腾算子的两种优化方案。分别在隔离工作树实现，保留正确性和性能证据，
> 同一 NPU 上串行测量，记录比较结论；未经确认不合并或删除工作树。

Coordinator 根据 templates/worker-prompt.md 输出准确启动目录和一段已填充的提示词，
只包含 Worker 身份、工作树目录、目标环境可读的 SKILL.md 路径及任务处理规则。
用户手动启动 Agent 并粘贴提示；Coordinator 不自动启动 Agent。
启动无需 task.md 或预先创建 Variant/Run；工作树或 Skill 路径不确定时先补齐，不输出占位符。
Worker 读取已链接 Campaign 的 README；若已提供具体任务（可与启动提示一起粘贴），核实条件后执行，否则报告就绪并等待。
需要 Run 的任务才记录 task.md，在 result.md 保存状态和证据，结束后直接同步索引；无需 Coordinator 分配 Run 或登记结果。
只请求准备工作区时，返回路径和启动提示，不自动开始执行。

### 在现有任务中验证代码

Worker 可在当前工作树内串行验证，也可按任务需要在项目 `worktrees/` 下创建独占的临时工作树，无需 Coordinator 逐次分配。用户指定验证位置或方式时按约定执行。

- **验证 bugfix**。从当前 HEAD 新建 `verify/bugfix-123` 分支，cherry-pick 指定的修复提交，运行算子回归测试。验证后切回原分支，保留验证分支。
- **验证另一分支**。要测试完整版本，先将分支固定到具体提交。若只取某些文件、目录或补丁，保留基础提交、来源和可恢复的差异，结论限定在实际组合的源码上。

原工作树有未提交改动或需并行对照时，可按[源码验证步骤](references/benchmarking.md)创建临时工作树。每个临时目录使用随机后缀。同一活动 Run 可使用多个临时工作树，沿用原 Campaign 和 Variant，直接写入原 Run 的绝对产物目录，不另建 Campaign 或链接。

索引保留任务工作树路径。Worker 在 `result.md` 记录每个临时工作树的路径、用途、实际源码及清理情况。仅在清理已获授权、进程已停止且代码和证据可恢复时，才移除本次创建的临时工作树。

## 按需能力

- references/experiments.md：实验身份、索引、状态、恢复与所有权。
- [更新脚本](scripts/update_campaign.py)负责创建 Run 目录和更新索引。用法及 NFS 边界见[实验管理](references/experiments.md)。
- references/directory-context.md：当前目录识别、角色选择和上层说明的安全生成。
- [验证与性能证据](references/benchmarking.md)涵盖源码验证、临时工作树、环境和设备隔离。
- templates/task.md、result.md、proposal.md、campaign.json：轻量模板。
- templates/worker-prompt.md：Coordinator 输出给用户手动粘贴的启动提示，不复制成每个 Run 的文件。

## 开发验证

```bash
python3 -m unittest discover -s tests -v
```
