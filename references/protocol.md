# V5.5 录入协议

工作目录中四个 JSON 均为 UTF-8。全量扫描按源文件原始行号定位，每行包括空行都要覆盖，空文件及二进制使用 [0,0]。工具固定完整 SHA256、权限中的可执行位和原文行段。二进制需用合适工具理解用途，无法读取或理解就在 unresolved 登记。文本块不能只标成“详见原文”。SKILL.md 必须至少含一条真正的规则。脚本、测试、示例里额外发现的约束要另立规则，示例中的值不能自动成为通用硬约束。

## A.json 与 B.json

两个文件均按以下格式。先固定稳定 ID 和行号。A 顺向，B 根据原包和真实用法逆向抽取，独立说明 meaning。允许用同一模型两次审阅，必须如实记录。对齐时复查 meaning、例外和每个差异，工具先重算 tier 再比对除 meaning 外的结构字段。记录最早的不同版本和审查依据到 evidence/。解决分歧后才同步更正，涉及的 ID 留在 review.disputed 便于追溯。发现漏条应补充两路，禁止只为了相同而改值。

示例原文第 4 行为“发布配置中的 enabled 必须为真”。
```json
{"method":"本轮实际方法与模型","records":[
 {"id":"M1","file":"SKILL.md","lines":[1,3],"kind":"metadata","meaning":"名称与触发条件","rules":["R1"]},
 {"id":"R1","file":"SKILL.md","lines":[4,4],"kind":"rule","meaning":"发布前检查开关已显式打开",
 "scope":"release","role":"must",
 "formal_expr":{"op":"cmp","field":"enabled","cmp":"eq","value":true},
 "bind":{"enabled":{"from":"path","path":"$.enabled","type":"Bool"}},
 "residual":"","evidence_requirements":[]}
]}
```

其他非规则记录 kind 可用 metadata、example、resource、test、structure、reference。列出 rules 关联 ID 和具体使用方式。完整流程、能力触发和交付规范也要归入 rule。角色可用 must、forbid、should、may、procedure、judgment、definition。检查标题限定的义务强度。例如 Output Required 下的必交项归 must，不能仅因处于流程中就标 procedure。校验反例时同时检查规则结果与整份输入的状态，必交项明确缺失应触发 FAIL。公式一律表示合规条件。禁止某值就写不等于该值。作用域使用稳定标签，普遍适用则 always。

- 不填写 tier。系统根据最终表达式自动分层，忽略输入中的旧标签。没有剩余语义或额外证据要求时，单字段等于、不等于、在名单内或名单外归入 L1_light，阈值、跨字段和组合条件归入 L1_lean。所有含公式的层级都执行 Lean 样例检查和变异测试。层级只描述表达能力，不能证明原文已完整转化。
- L2_hybrid 保留所有硬条件及完整 residual 或证据要求。L3_context 仅在无法可靠表示公式时使用，formal_expr 为 null，bind 为 {}，residual 详细写明适用条件、判断顺序、例外、证据、失败与纠正。完整吸收要求这些能力也可照此使用。若缺关键事实或不知道该怎样判断，登记 unresolved。evidence_requirements 数组元素例如 {"kind":"platform_run_log","missing_verdict":"NEEDS_CONTEXT","description":"核对部署回执"}，缺客观实现的证据用 U。无需额外证据填 []。
- 先找各自能被反例推翻的条件，再决定剩余内容。对“必须交付哪些材料、满足哪些项目、哪些例外允许缺项”按场景逐项拆分。能从事实独立判定的条件写入公式；只凭字段存在无法判断内容质量，保留检查方法。已有完整清单时逐件移除验证，缺件应触发失败。清单未提供或无法识别时保留未知，不要让模型直接填一个“全部合格”的布尔值。仅当找不到有依据、可观察的条件时才整条保留为语境判断。
- 绑定值类型为 Bool、Nat、String、List Bool、List String、Option String。YAML 或 JSON 只接受单个文档。路径支持 $.spec.name、$.items[0]、$.items[*].id。from 可为 path、path_exists、path_keys、path_max_len。path 支持 transform 为 len、max_len、parse_mi、image_tag。len 先区分字符数、数组项数与对象键数。正式包遇到该路径的计数单位未在规则样例中验证时返回 U，回查原文和输入，不据此推断业务失败。区分字段缺失和断言字段必须存在。直接从报告读出的数值或计数在 path 绑定中标记 "measurement":true，限无转换的 Nat 或 Int。类型错误时缺乏有效测量，判 U。不要将配置字面量要求标成测量。Python AST 的 from 可为 ast_call_exists 及 ast_call_kwarg_eq，给出 func，后者另给 kwarg 和 value。复杂语法和外部资源不得臆造解析器，保留原检查器、输入、版本、运行命令和证据步骤。
- formal_expr 支持 cmp 的 eq/ne/lt/le/gt/ge、in_set 或 not_in_set 的 field/values、keys_exact 的 field/keys、set_eq 的 field/target_field、all_true 的 field、and/or 的 args 及 not 的 arg。数值还支持 ceil_div_eq、floor_div_eq（out/num/unit），mul_eq（out/src/mul），map_bool（out/cond/on_true/on_false），override_priority（out/special/fallback），luma_proof（out/wait/amount/unit/bound/cmp/mul/inc）。字段名用英文标识符。空列表全称判断为真，需要非空时另加长度约束。

## cases.json

每条规则给出预期明确的正常、边界和最小反例，先独立从原文判定，再执行。尽量采用不同措辞、新场景或等价改写。机器会补缺输入和域外两项。always 改测另一作用域仍然适用。raw 是原始对象内容，不是公式。facts 是期望抽出的字段，holds 是独立判断的硬条件真假，expect 是综合状态。需语境的正例应为 NEEDS_CONTEXT，缺外部事实按证据要求。L3 不写 facts 和 holds，改用 review 记录独立预期 P 或 F，expect 通常为 NEEDS_CONTEXT。why 要写具体裁决理由。机器不会伪造复核答案。
```json
{"R1":{
 "normal":{"raw":"enabled: true","facts":{"enabled":true},"holds":true,"expect":"P","why":"明确启用"},
 "boundary":{"raw":"{\"enabled\":true,\"note\":\"off\"}","facts":{"enabled":true},"holds":true,"expect":"P","why":"旁注不覆盖开关"},
 "counter":{"raw":"enabled: false","facts":{"enabled":false},"holds":false,"expect":"F","why":"开关关闭"}
}}
```
变异未被抓住时，优先用触发差异的边界样本，或拆分独立约束后重新验证。无法区分的争议项不能硬判。Lean 验证的是这些具体样例上的形式条件与期望一致，不能推出所有输入都等价。

## review.json 与真实证据

- coverage_review 写逐项回查结果，必须复核标题、引用、代码分支、默认值、上游依赖、正反例、测试的实际检查对象及两路自然语言差异。unresolved 为具体缺口数组。dependencies 记录实际需要的外部材料和工具，每项含 name、status 为 verified 和 evidence，未验证不能填 verified。外链资料按原包实际依赖识别，禁止因不可访问直接略过。
- 在独立副本运行经检查的本地原生测试。每组日志放在 WORK/evidence/，native 每项需要 {"files":["tests/test_a.py"],"command":"实际命令","log":"run.log","sha256":"sha256:完整十六进制","checked":1,"exit":0,"failed":0,"skipped":0}。用 shasum -a 256 核对。覆盖所有测试文件，包括测试数据。记录实际断言和跳过情况。无套件写 native 为 [] 及 no_native_tests 说明检索范围，此时仍必须运行各规则的独立样例。禁止绕过失败、跳过或零断言，来源缺陷先查因再补齐、复测。
- disputed 只记已依据原文消解的历史分歧 ID。仍有分歧写入 unresolved，工具阻止整包发布。旧版审批数据不参与判定。
- usage 无可靠数据为 null，有真实回执则填 source、input_tokens、cached_tokens、output_tokens。不要用字符数替代。原始脚本、测试与附件会完整进入 source/，核查其中的敏感信息和许可后再交付。工具根据录入信息检查覆盖，无法独立认证模型独立性或自然语言无遗漏。

## 两路都容易忽略的判断

按原文的命令强度、对象、作用域三个维度分别归类。先查章节名、清单归属和示例边界，再判断正文。明确要求使用某写法时，有效性需结合语境判断不等于建议。保留原句的义务强度，把“怎样才算有意义或合适”放入 residual。若只有模糊质量目标、没有可直接执行的具体动作，保留主观裁量与证据要求。例子说明允许的一种实现，不得把示例版本锁成唯一值。不要把条件归到邻近标题的作用域。仅见局部片段且上下文无法定界时明确呈报分歧，避免猜成通用要求。 

比较两个有符号整数时可用 {"op":"compare_fields","field":"actual","other":"target","cmp":"ge"}，两项类型均为 Int。先按相同精度无损换算到整数单位，不能通过舍入掩盖超标。原包外必需的已核查材料（如固定版本的规范和许可证）可放 WORK/annex，review.json 的 annex 须逐项记录相对路径到 sha256:完整摘要的映射。不要打包外部秘密或未授权的工具。对 Skill 目录外、已获授权的仓库 Markdown 相对引用，将文件按最近共同目录下的相对路径原样存入 annex 并登记摘要。例如 ../../README.md 对应 annex/README.md。原件、附件和摘要必须一致。缺失、链接跳转或未获授权的引用继续列为缺口。

区分“清单中有此文件”和“文件内容满足要求”。不同证据层次分开评估，必要时分 scope。path_exists 只表示目标非空值，false 也是存在，不能用它表示真假状态。覆盖必需对象并不限制额外对象，除非原文要求完全一致，否则不要把全量集合相等当作覆盖。

反向复核条件句时，去掉触发动作再试一次。原文“做 X 时必须 Y”只约束已经发生的 X，不能推出“必须做 X”。没有独立原文依据，不得把触发动作、模板或计算输出变成上游必交件。把触发范围写入 scope 或 residual，并在已有边界证据中记录未触发时的预期。不得假设前件成立。
