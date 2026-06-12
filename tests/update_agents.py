import sys
sys.stdout.reconfigure(encoding='utf-8')

path = r"d:\claude\yinziwajue\AGENTS.md"
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

old = """# 工作铁律

基于 Superpowers 方法论，按任务复杂度调节执行力度。"""

new = """# 工作铁律

基于 Superpowers 方法论，按任务复杂度调节执行力度。

## Superpowers 技能映射（强制调用）

每次对话/任务开始，必须根据场景调用对应 Superpowers Skill：

| 场景 | 强制调用的Skill | 触发条件 |
|------|----------------|---------|
| 开始任何工作 | using-superpowers | 每次新对话的首个任务 |
| 新功能/创意/组件设计 | brainstorming | 任何创建、构建、修改行为的工作 |
| 多步任务/复杂需求 | writing-plans | 需要拆分步骤的spec或需求 |
| 写代码/修bug | test-driven-development | 实现任何功能或修复之前 |
| 遇到bug/测试失败 | systematic-debugging | 任何bug、test failure、异常行为 |
| 声称工作完成 | verification-before-completion | 声称完成/修复/通过之前 |
| 需要review | requesting-code-review | 完成任务、实现功能、合并前 |
| 接收review反馈 | receiving-code-review | 收到code review时 |
| 多任务并行 | dispatching-parallel-agents | 2+独立任务可并行时 |
| 执行已有计划 | executing-plans | 有实现计划需要执行时 |
| 分支开发完成 | finishing-a-development-branch | 实现完成、测试通过后 |
| 需要隔离工作区 | using-git-worktrees | 开始需要隔离的feature时 |

**铁律：不调用对应Skill就开始工作 = 违规。**"""

if old in content:
    content = content.replace(old, new)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print("AGENTS.md updated with Superpowers skill mapping")
else:
    print("Pattern not found, checking content start...")
    print(content[:200])
