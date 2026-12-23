<!-- BEGIN operator-project:<primary-repository-absolute-path> -->
# 昇腾算子项目目录说明

本段仅适用于主仓库 <primary-repository-absolute-path> 及其 Git 注册工作树，
不适用于同一父目录下的其他项目。使用前以 Git 元数据核实路径。

| 位置 | 用途 |
|---|---|
| <primary-repository-absolute-path> | 主仓库，保留实际目录名；默认协调、汇总和组织集成 |
| <worktrees-root-absolute-path> | 任务工作树和验证用临时工作树的存放目录 |
| <worktrees-root-absolute-path>/.ignore | 默认由 Coordinator 维护，供 Codex CLI 搜索直接子工作树的 `.agent-artifacts` 链接内的文件 |
| <artifact-root-absolute-path> | 工作树之外的持久 Campaign、Variant、Run 与证据 |
| <project-container-absolute-path>/AGENTS.md | 本项目布局和角色入口说明 |

## 当前位置决定默认职责

- 在本项目注册的任务或临时 worktree 内（包括子目录），作为 Worker，先回到工作树根目录并核实归属。
- 在本项目主仓库或已确认的项目容器：默认 Coordinator。
- 检查 git worktree list --porcelain；不要按目录名、分支名或 .git 文件外观猜测。
- 用户明确指定角色时尊重指定；角色判断本身不授予修改、提交、合并或删除权限。
- 位置或项目身份不确定时先询问，禁止接管其他项目。

## Worker 启动

由用户粘贴 Coordinator 提供的启动提示，读取指定 SKILL.md 并核实工作树，
已有具体任务则按 Skill 核实条件后执行，否则报告就绪并等待；启动不要求 task.md，不修改项目原有指令文件。
Coordinator 新建的任务工作树默认通过 `.agent-artifacts` 链接到同名 Campaign。
所链接专题的 README.md 解释工作树用途，`variants/<variant-id>/runs/<run-id>/` 保存执行记录。新 Run 使用统一脚本的 `--create-run` 分配 ID 和目录，时间前缀取创建主机的本地时间。目录名最长 96 个字符，其中 `purpose` 最长 75 个字符，需写清执行意图。
具体任务明确后在已确认的 Campaign 内按需创建 Variant/Run。Worker 不自行新建 Campaign 或任务工作树，也不根据最新记录猜测任务。
Worker 可为自己的活动 Run 按需创建临时工作树，直接使用原 Run 的绝对路径，无需创建链接。按 Skill 记录验证和清理情况，结束后用统一更新脚本登记本次结果。
<!-- END operator-project:<primary-repository-absolute-path> -->
