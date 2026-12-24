# Cluemend v3.0 / v3.1　连续修订与证据复用

**[查看后续真实模型预试](../experiments/cluemend-live/README.md)**　12 篇、72 轮，含 GPT-4.1 mini 和 6.3 Astra 的全文直读与 Cluemend 对照，以及逐请求用量。

[查看实验表和局限](../experiments/CLUEMEND.md) · [工作区](../storygraph/cluemend.py) · [查询刷新](../storygraph/clue_refresh.py) · [配对回放](../storygraph/clue_scope.py)

研究入口与 v2.3 并存。原有工作区和数据库格式未修改，网页上的复核优先级仍采用原逻辑。当前 v3 支持单段正文替换、版本内推理和接受或拒绝提案。它不会替作者改写后文，也不会自动写回原故事。基线为 `ae8968f`，本地标签 `v2.3-preserved`。

## 用四段故事理解一次修订

在仓库根目录使用 Python 3.11+，无需密钥、第三方库或网络。

```sh
python -m storygraph.clue_cli run experiments/cluemend-data/lookup-example.json
```

| 段 | 改动 | 要重新提取吗 | 本次修订建议 |
|---|---|---|---|
| b1 | 她捡到信 → 她捡到地图 | 是，正文已变 | 目标本身不评分 |
| b2 | 她抄下了上面的密码 | 是，“上面”指向了新的物品 | PRESERVE，抄写动作仍成立 |
| b3 | 她用密码开门 | 否，条件仍是有密码 | PRESERVE |
| b4 | 她如实注明密码抄自信件 | 否，条件仍限定信件来源 | REPAIR，原先的支持消失 |

b2 要重新理解却可以保留。b4 无需重新理解却必须改。这是两个不同的判断。示例内含手工证据与查询回包，命令只做回放，无法把任意小说直接变成已验证的证据。

## 版本与接口

- [工作区](../storygraph/cluemend.py) 的 `build` 接收有序的段落 ID 和正文。可用 `from_v23` 从已校验的 v2.3 故事读入有效正文和初始事实，不导入旧的依赖边或判断标签。锁和支线权限仍由原应用管理，研究时请使用副本。
- `Workspace(snapshot).propose(edit, extractor, model=...)` 对最后接受的版本提出一次替换。保存返回的 `audit` 和 `scope`。调用同一实例的 `accept(proposal)` 或 `reject(proposal)`。接受后旧草案失效。接受修改可留下待办的 REPAIR，下轮按已接受正文重新判断。对齐失败、不可行或超出推理上限的提案不能接受。提取失败会抛出异常并保留原稿，评测时该轮记缺答。
- 可序列化 `workspace.snapshot` 并用 `Workspace(snapshot)` 恢复。草案和本地计算缓存不写入快照。每条分支使用独立实例。同一进程内有过期版本检查，可用 `parent_version` 绑定请求。该接口不提供多进程数据库并发写入。
- 命令行 `run` 接收样例所示的录制数据。初始输入可改为 `v23` 故事加 `story_id`，或 `snapshot` 加 `model`。可用 `--output 新文件.json`，输出含 accepted snapshot 和逐轮记录。另可直接执行 `python -m storygraph.clue_cli compare parent.json proposed.json b1 --strategy symbolic`，两个文件各为快照本体。
- 在正式模型实验中，`storygraph.clue_adapter.model_extractor(call)` 将显式传入的 JSON 函数转换为提取器。一个段落可能需要多轮上下文请求。调用者要逐请求记录用量、失败、缓存与时间。代码没有默认模型调用，当前实验没有用 API。

## 证据契约与判定边界

1. 记录只覆盖一个 Beat。claim 以本段内稳定的语义角色 ID 和原文锚点识别，锚点使用 Unicode 码点的左闭右开区间。前提按具名组求 AND，组内备选求 OR，可限定 `source=[beat_id,claim_id]`。事实按视角、属性、类型和值匹配。旧来源变化时保持语义角色 ID 稳定。
2. 同一段内先检查全部激活的主张，只应用有支持的效果。先撤销指定来源，再写入。同值来源累积，异值覆盖。显式引用可表示为源主张产生一个事实，消费端要求该来源。硬判断独立于道具、人物的软关联。
3. 提取器只收到本段和受控查询。主机记录文本、前缀表查询及其有序答案，包括空结果。按段重跑，若输入、锚点、签名或策略变化则整体替换该记录。缓存按闭包及局部解释复用支持，始终重算新标签。未发出的查询无法由主机发现，整篇查询会随任一正文变化失效。
4. 稳定 ID、选项含义与来源绑定一致的选择在前后稿共享。条件可改变主张、效果与故事时间，时间相同按正文顺序。约束为禁止出现的部分赋值。两侧都激活的对齐主张或任一个条件组新失去支持，均算本次损失。先对段内各损失求并，再在可行读法对间判断。所有读法均有新增损失为 REPAIR。没有新增损失且所有读法中新稿均成立为 PRESERVE。其余为 REVIEW。
5. `scope.complete` 标记整轮是否完整。无解或超限时部分显示标签可能是 REVIEW，必须同时看 `incomplete` 并将未完成项按 INCOMPLETE 计分。主张或组无法对齐时，包含它的支持闭包也保守标记未完成。软件不自动裁决模糊的角色对齐。
6. `strategy=auto` 默认在全局候选数不超过 128 时枚举，否则用有序多值决策图投影。符号模式的 128 限制单个查询的可行投影行数，默认最多 200,000 个非终端节点。两种上限的含义不同。闭包取两版所有潜在写入、覆盖、撤销和具名来源。缓存见证只用于同一对快照。参见 [求解器](../storygraph/clue_worlds.py)。
7. [可选核验](../storygraph/clue_checks.py) 默认预算为零。切换后的首次提案用 `handoff=True` 重新验证导入记录。提供 `read_rule` 和 `count_tokens` 后可按覆盖新增段落数除以请求输入 token 选择规则。校正父稿后重新施加同一编辑。选项核验需提供 `read_options` 与 `option_budget`，仅在固定证据上排除有原文引证的选项，重新推理并拒绝空集。锚点命中不能证明解释正确。核验示例为预设回包，详见 [实验代码](../experiments/cluemend_checks.py)。
