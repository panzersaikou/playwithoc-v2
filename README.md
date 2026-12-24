# PlayWithOC v2 · 故事写作与事件图

**[真实模型实验结果 · 12 篇故事、72 轮修改](experiments/cluemend-live/README.md)** · [逐故事分数](experiments/cluemend-live/heldout/scores.json) · [调用用量](experiments/cluemend-live/heldout/usage.json)

**[Cluemend v3.0 / v3.1 研究入口](docs/CLUEMEND.md)** · [受控实验结果与正式评测方案](experiments/CLUEMEND.md)

研究版在最后一次接受的稿件上预测修订范围，分别记录需要重新理解和需要修改的段落。现有网页仍使用 v2.3。以下为原版应用与前期研究背景。

**[当前进展与实验目标](experiments/README.md)** · [45 条语义样本](experiments/injection.txt) · [模型对照脚本](experiments/direct.py)

PlayWithOC 帮作者回答一个问题：改掉一段剧情，后面哪些地方也得改？模型提取事件和条件，本地程序沿依赖关系找出受影响的段落，作者决定如何修订。

**最新预试**　在 12 篇构造的中文短故事上，GPT-4.1 mini 接入 Cluemend 后，三类 Macro-F1 从 45.86 升至 55.41，必改命中从 14/87 升至 37/87。误放行仍为 27/87，token 用量增至 2.62 倍。Astra 全文直读为 99.68。小模型增益的按故事配对区间跨零，尚未证明能稳定提升或节省开销。

## 体验当前工作区

**[下载离线互动示例](https://github.com/panzersaikou/playwithoc-v2/raw/refs/heads/main/docs/PlayWithOC-Preview.html)** · [写作页截图](docs/PlayWithOC-Authoring.jpg) · [事件图截图](docs/PlayWithOC-Graph.jpg)

用浏览器打开下载的 HTML，点「试试取消 Beat 1」，再点选「打开密室」。示例使用虚构的《王城的银钥匙》，包含预先算好的影响结果，不需要登录、模型或数据库。可以直接转发这一个文件。

完整工作区沿用原版的白底紫色三栏。点左侧角色的 Beat 标签，或右侧时间线卡片，在中间查看情节和场景属性。打开「修订」分析改动，再切回「事件图」查阅关联段落，未提交的分析会保留。导入案例、切换故事、补建语义图和写回原故事都在「故事管理」中。

**[v2.3 使用说明](docs/V2_3.md) · 左侧创建 OC 并加入当前故事，AI 提取地点、时间与关键道具，Beat 卡片和图共享场景属性。** 更新后请重新构建 Vue 写作界面。

**[v2.2 使用说明](docs/V2_2.md) · 旧 Beat 批量共用地点、事件要点自动提取、按线索和相似度检索。** 本地检索和单独补地点无需模型。可选模型提炼会核对原文引句。

**v2.1：写作中添加主角、逐 Beat 确认地点、修正未知地点传播。** 更新命令、现有故事操作和验收步骤见 [v2.1 使用说明](docs/V2_1.md)。

以**事件**为修订单元的故事实验原型。在生成正文时同时生成角色、地点、状态前提、状态变化和关键事件引用；编辑后沿依赖分析影响范围，再生成和校验重写候选。

这是在原 PlayWithOC 工作流上加入事件图的研究原型。原版 `panzersaikou/playwithoc-demo` 仓库保持不变；v2 已恢复 `backend_new/` 和 `frontend/interact/`，保留 OC、世界观、Episode/Beat、生成、Finalize、Director 和分支 API，并新增图修订入口。当前算法对照比较的是原版的**共同人物候选门槛**，不是完整 v1 LLM 的最终输出。

**从已有故事继续，请先看 [完整继承版使用说明](docs/USAGE.md)。** 启动 `python -m storygraph.legacy_server` 后，5001 端口提供首页、原 API 和 `/graph/` 图页面，构建前端后也直接提供完整故事工作区；原前端的 `/playwithoc-live` 页面增加了 Event Graph 按钮。下方 8020 命令仍是无需额外依赖的独立图实验室。

项目仓库：https://github.com/panzersaikou/playwithoc-v2 。首次使用建议阅读 [5 分钟图测试](docs/quickstart.md)；阶段进展与待验证项见 [进展记录](docs/progress.md)。

## 连接真实故事 API

在已安装 Python 依赖的环境中运行 `python scripts/configure_api.py`，在本机复用旧配置或输入实际 key，向导会检查原故事和图接口。完整安装步骤见 [USAGE.md](docs/USAGE.md)。

直接使用 DeepSeek 官方 Pro：`python scripts/configure_api.py --deepseek-pro`。自动填写官方地址和 `deepseek-v4-pro`，只需在本机输入 key，然后检查故事与图 API。

## 独立图案例

需要 Python **3.11+**。独立图算法案例和 8020 服务使用标准库，无需 pip、npm、Neo4j 或 API key。完整故事工作流及集成测试需要安装 `backend_new/requirements.txt`。

```bash
cd playwithoc-v2
python3 -m storygraph.server
```

打开 **http://127.0.0.1:8020**。

1. 打开右上角“故事管理”，选择“跨人物传播”，点击“载入案例”。系统已预填“取消 Alice 告知入口”的修改。
2. 点击“分析改动范围”。v2 会标记 `e2` 和 `e4` 必须修复；v1 的人物门槛会遗漏 `e4`。
3. 查看图路径、前提失效原因、baseline 对照。回到“事件图”，勾选“修订图”查看更新后的依赖。
4. 载入“独立来源阻断传播”。Mira 另有地图时，`e4` 不再必须修复，但仍可能列为建议复核。
5. 载入“同一关键事件的前后引用”。修改失窃地点，同时检查早期预示和后续回忆。
6. 调整权重后重新分析。权重影响复核优先级，不能关闭已失效的硬依赖。

不接模型时，可以在“手动修复受影响事件”中提供补丁。跨人物案例可填写以下补丁取消两项失去依据的行为，再提交修订：

```json
{"e2":{"status":"cancelled"},"e4":{"status":"cancelled"}}
```

这是演示结构化更新的一种修复方式，不代表高质量文学重写。手动文本只通过结构检查，不会显示成“模型已验证”。

## 接入真实模型

```bash
cp .env.example .env
```

在 `.env` 填写你实际使用的 OpenAI-compatible Chat Completions endpoint、API key 和 model，然后重启服务：

```dotenv
LLM_BASE_URL=https://your-provider.example/v1
LLM_API_KEY=your-local-key
LLM_MODEL=your-model-name
```

密钥仅在本地服务读取，不返回网页、不进入版本记录、不提交 Git。生成、提出修改、重写和文本核对会发送当前故事给你配置的模型服务。

- **生成文本并建图**：一次生成一个事件及其图契约，验证 ID、前提和引用，再以独立模型请求检查文本与结构，最后原子保存。
- **由模型同步修改正文和契约**：自然语言编辑转换为事件补丁，然后运行图影响分析。
- **模型重写并验证**：修复必须修改的事件，逐项核对文本与图；生成候选后仍需点击提交。
- 模型未配置、返回无效 JSON、前提仍不满足或检查失败时，不保存伪造结果。

**本次交付没有运行真实 LLM 请求。** 已用受控测试响应验证接口流程；真实模型的可靠性、叙事质量和成本尚未测量。

## 图表示与编辑规则

每个事件有稳定 ID、顺序、参与人物、地点、原文、`requires`、`effects`、`references`。同一关键事件在其他片段中的出现用 `references.event_id` 连接，不能按相似标题自动合并。

| 结构 | 语义 |
|---|---|
| `scope=world` | 叙述确定的世界事实 |
| `scope=角色ID` | 该角色的信念；不自动等同于世界真相 |
| `requires` | 外层 AND、内层 OR 的必要前提组 |
| `effects` | 事件成立后，对状态槽进行赋值 |
| `references` | 对同一事件特定字段的回忆、提及、因果引用或预示 |
| `important` | 关键事件索引及图中突出显示；不是强制传播权重 |
| `locked` | 禁止编辑该事件；冲突必须显式解决 |

相同状态值保留独立来源；不同值的后续赋值取代旧值。取消事件后按时间重新计算支持，未来证据不会倒填过去。角色缺少一个信息来源意味着“失去这个支持”，不自动生成相反信念。

v2 输出三种非目标判断：

- `rewrite`：明确的状态前提或必要事件引用失效。
- `review`：加权路径优先级达到阈值，但没有证明必须改写。
- `preserve`：未达到复核阈值且没有硬依赖失效。

“双向”表示检查前文引用、查询已有前提来源以及后续依赖；**不自动发明过去的事件来保住结局**。在双向模式下作者可提供前文修复补丁。forward 模式保持前文，发现冲突会报告。

文本改写与图更新必须一致。直接编辑正文时，需要同时调整契约；程序不能从任意文本编辑确定性地推导语义。使用自然语言模型入口可自动提出契约，仍需验证。

## 权重

默认：状态依赖 0.95、事件引用 0.85、共同人物 0.20、共同地点 0.10、衰减 0.85、复核阈值 0.35。

路径优先级为每条边权重与逐跳衰减的乘积，取最高分路径。分数**不是概率、不是训练结果**；共同参与和共同地点只作为弱关联。编辑前后的边取并集，以免撤回一条边时失去其影响踪迹。硬依赖检查独立于权重。

## Baseline 与验证

固定 baseline commit：`52c0cd14a286e89b44a4a6673fbf5421794c2130`。

`baseline/original/` 保存原始引擎、客户端、引擎测试和相关文档的六个文件，字节校验值在 `baseline/checksums.json`。它不是旧应用完整副本，完整 v1 请使用原仓库此 commit。

```bash
python3 scripts/verify_baseline.py
python3 -m unittest discover -s tests -v
python3 scripts/evaluate.py
```

结果见 `docs/fixture_results.json`。六个案例是人工设计的算法回归样例，**不能当作模型性能或论文实验结果**。报告分别列出 v1 候选、v2 必须修复、v2 复核范围，避免把候选门槛误当成最终分类。

可选网页检查需要 Playwright 和可运行的浏览器。先启动服务，再运行 `python scripts/ui_smoke.py`。交付环境缺少可启动的本地 Chromium，云浏览器也不能连接本地服务，因此**网页交互自动检查未执行成功**；HTTP 流程、JavaScript 语法和后端测试已验证。

## 导入原项目

```bash
python3 scripts/import_v1.py /path/to/playwithoc-demo/backend_new/sagas/SAGA/episodes/EPISODE \
  --branch main --output data/imported_story.json
```

在网页点击“导入 JSON”。导入器保留已接受正文（无 final 时使用 draft）、人物资料和世界快照，不读取未接受的候选；它不伪造旧项目不存在的语义依赖。缺少契约时需补图。分支祖先自动纳入并锁定。完整继承版可以直接在网页选择已有故事并补图、修订、应用回原工作区，无需手工导入 JSON。

## 项目结构

```text
storygraph/model.py       事件契约与输入校验
storygraph/engine.py      状态重算、建图、影响传播、v1 候选门槛
storygraph/llm.py         生成 / 修改 / 重写 / 独立文本检查
storygraph/service.py     预览、候选、修复和提交工作流
storygraph/store.py       SQLite 版本、分支、原子提交、过期计划保护
storygraph/server.py      本地 HTTP API
web/                     事件时间线、图、编辑、权重、对照界面
examples/                可直接导入的结构化故事
baseline/                固定原版参考文件与校验
tests/                   正确性、失败路径和持久化测试
scripts/                 评估、旧数据导入、校验、可选 UI 检查
docs/                    设计限制与实际验证记录
```

图版本数据在 `data/`，原故事数据在配置的 `sagas/`，均不进入 Git。当前实现按时间重算状态，并用固定点检查引用失效；它还不是性能优化后的增量数据库算法。图的弱关联建立是二次复杂度，原型限制每个故事 400 个事件。未实现训练权重、自动最小修复求解器、实体别名消歧、多人实时编辑和叙事图 Neo4j 存储；原 OC/世界观仍使用 Neo4j。

## 获取代码

```bash
git clone https://github.com/panzersaikou/playwithoc-v2.git
cd playwithoc-v2
python3 -m storygraph.server
```

如果已有此仓库的干净 checkout，可以使用 `git pull --ff-only` 更新。原始 ZIP 解压目录没有 `.git`，建议另建目录 clone，保留旧目录中的本地数据。

原版未声明开源许可证；此重构也未擅自添加开源许可。
