# 直接调用与交接

## 认包

deliver、consult、apply 使用当前 Skill 的引擎。发布包包含完整规则及配套资料，新包附 skill-kit.json。老版 5.5 的 checksums、audit、来源与规则核对通过也可调用，无需改写旧包。pin 覆盖包内文件清单与摘要。校验和只检查一致性，来源可信度另核。已取得交付 pin 时传完整 `--pin sha256:…`，对不上就停下核对。list 仅显示指针，不代表文件仍可用。登记在 `~/.local/share/formsy/knowledge-packages`，可通过 FORMSY_KNOWLEDGE_HOME 隔离项目。同一内容重新登记会更新位置。未登记的包直接传目录。不直接执行包内 engine、原始脚本或安装依赖。

## 读懂判定

1. 按 scope 看适用条件，always 全局生效。作用域缺失、拼写错误、多个候选未能排除时不能放行。不同对象、阶段、角或工具分别核对。只选一条做咨询不能代表全包验收。
2. 结合 meaning、source、support、contrast、bind 和 residual。must / forbid 是硬约束，公式为合规条件，禁止项不可再反转。should / may 是建议或许可；procedure、definition 和 judgment 结合顺序和语境核对。规则冲突回原文查优先级、例外、适用版本；仍有冲突就列出依据待决。
3. apply 使用真实输入，逐条返回 rule_ref、role、fact_paths、file_sha256、engine_ver 和依据。P 仅证明该项条件满足。F 说明与规则冲突。U 要补事实、修正格式或核对提取路径。N 明确不适用，不计成功。NEEDS_CONTEXT 需要外部证据或专业判断，由当前模型按 residual 和 evidence_requirements 主动查找已授权证据、核对例外与反例，保留原始状态，另列判断依据。缺少证据时明确缺口，不得编造结论。执行失败、无有效样本、缺证据均不等于通过。
4. 把握类型。规则若直接要求等于指定字面量，已观测到不同类型时判 F。缺值、复杂推导、格式歧义以及标记 measurement 的报告数值不套用这一判法。计数填成布尔值时无法得知实际数量，判 U。5.5 的 path_exists 表示路径存在且非 null。对 null 说明值为空。若输入为日志、原始网表等，先确认绑定支持；不可把人为填写的事实当作自动抽取证据。需要换算时记录单位和来源。
5. 文件状态 FAIL 表示硬约束违反；REVIEW 表示仍待核实；NOT_APPLICABLE 不放行；PASS 仅覆盖已请求范围的硬约束，仍报告建议和流程缺口。apply 的 gate_code 和默认进程退出码 1 表示存在硬失败，3 表示尚不能全部通过，0 表示各文件均 PASS。对话模式 --report-only 成功返回报告时进程退出码恒为 0，门禁仍以 gate_code 为准。receipt 关联版本、场景、文件和检查状态，不是签名。遇到 BLOCKED、缺少完整 JSON 或校验异常，停止正式判定。旧命令 check 逐条输出且任一 F 都返回 1，日常使用 apply。
6. 交给下游时附包目录与 pin，注明哪些结论来自本次执行、哪些来自模型对语境的判断；按规则编号把动作、反例、证据与待办交接。产物或包版本变化后重查。仅咨询时无需伪造文件，也不宣称执行了验收。
