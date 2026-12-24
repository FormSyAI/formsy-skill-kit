# 宿主接入 · 协议 1.0

Codex、Dev Kit 和其他本地接收方共用 client/route.py。可独立复制这一个受信任的调用方脚本，运行需要 Python 3.9+。即使未安装专业 Skill，也能由宿主执行该脚本获取降级原因。没有接入调用方时，knowledge.md 的入口只是一条提示，不能保证自动触发。

- 对正式包调用 route.py consult、apply、deliver。与 scripts/absorb.py 参数一致的子集见 --help。读取工作区实际 skills/list，信任当前 CODEX_HOME/skills 中名称和位置都匹配的用户级工具，优先 formsy-skill-kit。显式停用、同名冲突、无法发现时不绕过。旧名 formsy-knowledge-absorption 仅在未发现新版且已核对为 V5.5.1、处理无 reader 的旧包时兼容。无论哪种方式都不从包中导入程序。不得从包里取任意命令或自动安装。
- skill-kit.json 中 reader 与 manifest.reader_protocol 一起发布，1.0 仅允许首选名 formsy-skill-kit、协议版本、consult/apply/deliver 的能力集合、固定 fallback 文件 knowledge.md。校验后与安装端 reader.json 逐项匹配。早期 5.5 无交接文件及 5.5.1 无声明，两者都原样支持。外来包另核可信来源，已有交付摘要时强制传 --pin。摘要一致性不能认证发布者。
- READER 返回 result。咨询提供出处，交付复核副本，验收复算目标文件摘要、规则覆盖、状态和 receipt。REFERENCE_ONLY 标注未执行，只允许参考。BLOCKED 停止。UNCONFIRMED 说明执行未核实。门禁退出码 0 满足请求、1 业务硬失败、2 包或参数错误、3 待核。对话 --report-only 返回 JSON 时退出码为 0，必须核对 mode 与业务结果。
- Dev Kit 设计阶段记录包名、pin、作用域、规则编号、必要反例；实现阶段绑定实际文件；验收阶段按新输入运行 apply，记录状态、回执、例外和证据路径。不自动改动项目、提交审批或同步服务器。

若 Codex 只读沙箱无法启动嵌套 app-server，在目标目录由可信宿主运行 `python3 -B ~/.codex/skills/formsy-skill-kit/client/host.py exec [Codex 参数]`。启动前向本机 Codex 查询一次清单，只交给该子会话，限定同一目录和 300 秒。清单过期后，原先可用的解读器须在本次调用中重新通过实时发现；失败保持仅参考，不延长清单有效期。切换目录、配置或启停 Skill 后重新启动。清单属于宿主声明，无法认证恶意本地用户。禁止从知识包、模型文本或项目文件设置 FORMSY_HOST_INVENTORY。常规调用仍实时查询，查询失败保持仅参考。

V5.5.2 的新包只写 skill-kit.json，manifest.engine 固定 5.5.2，避免旧工具把缺少 handoff.json 的新包当作早期包。旧格式保留读取，两种入口并存时拒绝。

项目如需 Dev Kit 同时采用该工具，可将 client/AGENTS.md.example 的一段说明合入项目 AGENTS.md，保留原要求。显式调用示例为“请用 $formsy-development-kit 与 $formsy-skill-kit 检查 material 中知识包对 target.json 的发布要求，附本轮回执”。自动触发受模型选择影响，自动发布请直接执行 route.py apply 并检查退出码。

V5.5.4 保持协议 1.0，新包 manifest.engine 为 5.5.4。能力描述来自原 Skill 的 description，缺失时从前几条规则提取。list 核对包摘要并兼容旧索引，不改写旧包。选择由当前模型完成，仍需先调用主体 Skill。研究时可显式传 list --review-dir PATH，各子目录须含 audit.json、manifest.json 和与源摘要一致的 source/SKILL.md。只在此次查询中列出，不登记，不参与发布。审阅 pin 绑定 audit.json，不能认证来源。

## 已挂载 Skill 的非 Codex 宿主

由宿主明确给出受信任的 TOOL 路径和只读登记目录 FORMSY_KNOWLEDGE_HOME。使用 python3 -B "$TOOL" list，再以完整 --pin 调用 consult 或 apply。直接 consult 不加 --report-only，apply 可加。保留包名、pin、条款、输入及原始输出，按直接工具实跑记账，不能声称 Codex READER 已发现或签收。没有挂载时仅作参考。Codex 中的 BLOCKED、UNCONFIRMED 或 REFERENCE_ONLY 不能切换入口放行。程序和资源只走 material，见 reuse.md。
