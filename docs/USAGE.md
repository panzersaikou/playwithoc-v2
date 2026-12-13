# PlayWithOC v2：从原来的故事继续

新增功能请看 [v2.1：添加主角与确认地点](V2_1.md)，包括 Mac 更新步骤和从现有故事开始的测试顺序。

本版保留原来的 Vue 工作区、Flask 故事 API、OC/世界观管理和故事文件结构，在旁边加入事件图修订。此前交付的 8020 页面只是独立图实验室；完整继承版可在 5001 同时提供故事页面、原 API 和图工作区；开发模式也支持 8080 前端。

## 现在有哪些功能

| 功能 | 入口与状态 |
|---|---|
| OC 创建、查询、删除、头像上传 | 原页面和 API 保留；资料存储仍需要原 Neo4j |
| 世界观创建、查询 | 原页面和 API 保留；仍使用 Neo4j |
| Episode 初始化、选择角色、故事设定 | 原工作区保留 |
| 生成 Beat、回合推进、Finalize | 原 API 和故事提示词保留；生成响应增加图契约 |
| Director 对话、建议下一步 | 原调用流程保留 |
| 原版 Revise、Accept、Reject、Branch | 保留作为原流程和 baseline；**旧 Revise 仍使用人物筛选逻辑** |
| 事件图修订 | 新的 Event Graph 入口；按事实依赖和事件引用分析前后影响 |
| 现有故事补图 | 读取已接受正文、OC 和世界快照，模型补建契约并检查，不重写正文 |
| 重要事件、权重、影响解释 | 图页面提供关键事件索引、可调权重、必改/复核/保留与路径 |
| 版本、恢复、隔离分支 | 图工作区使用 SQLite 保存版本；恢复产生新版本 |
| 将图修订应用回故事 | 显式按钮；核对源版本、保存备份、写回原 Beat，并更新图状态 |
| 图片生成 | 原 story-only demo 已禁用，本版继续禁用；OC 静态头像上传保留 |

“保留 API”指保留生成代码、URL、输入输出协议以及 DeepSeek/AIGC 配置方式。密钥、Neo4j 数据、已有 sagas 和头像文件不会因为 clone 仓库而自动出现，需要使用你本机原有数据。

## 1. 更新代码与 Python 环境

如果已有干净的 v2 checkout，运行 `git pull --ff-only`。否则在新目录 clone：

```bash
git clone https://github.com/panzersaikou/playwithoc-v2.git
cd playwithoc-v2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend_new/requirements.txt
```

需要 Python 3.11+。前端沿用 Vue CLI，建议使用 Node 22。

## 2. 继续使用已有故事和 API 配置

把原项目 `backend_new/.env` 复制到 v2 的 `backend_new/.env`，保留你实际使用的 `LLM_PROVIDER`、`DEEPSEEK_*` 或 `AIGC_*`、`NEO4J_*`。不要把文件上传 GitHub。

首次测试建议复制原故事目录，命令只接受不存在的目标，不会覆盖已有文件：

```bash
python scripts/copy_v1_workspace.py /你的原项目/playwithoc-demo/backend_new/sagas
```

脚本默认复制到 v2 的 `backend_new/sagas`。**检查复制过来的 `.env`：如果其中 `STORY_WORKSPACE_ROOT` 指向旧项目，请改成 v2 新目录的绝对路径，或者留空以使用 v2 默认目录。** 如目标目录已存在，使用 `--target /新的空目录`，再相应设置 `STORY_WORKSPACE_ROOT`。

也可以直接把 `STORY_WORKSPACE_ROOT` 指向原来的 sagas，从同一批故事继续；这种情况下“应用到原故事”会修改那个目录。使用同一目录时先停掉旧后端，保持只有一个后端进程写入。

头像需要继续指向原 `STATIC_ASSET_ROOT`，或者复制原 `backend_new/static/oc_images` 到新项目相同位置。OC 和世界观仍使用你原来的 Neo4j 数据库。仅导入已有 episode 快照和测试图，无需连接 Neo4j。

原故事与图模块都遵循 `LLM_PROVIDER`：`aigc` 使用学校配置，`deepseek` 使用 DeepSeek 配置，`compatible` / `openai` 使用 `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL`。显式选择原服务时，旧的通用配置不会抢占图模块。完整后端优先读取 `backend_new/.env`，再补读根目录 `.env`；终端已导出的环境变量优先。

推荐运行本地向导（支持从旧 `.env` 导入 API 配置）：

```bash
python scripts/configure_api.py
```

密钥在你本机输入，不显示在终端，保存到被 git 忽略的 `backend_new/.env`。填写你原来实际可用的模型名称。向导发送两个简短请求，分别检查原故事与图接口，不发送已有故事。检查已保存的配置可用 `python scripts/configure_api.py --check`；保存但暂不请求模型可加 `--skip-check`。配置变更后重启服务。

### 使用 DeepSeek 官方 Pro

2026-12-12 已核对 [官方模型列表](https://api-docs.deepseek.com/quick_start/pricing/) 与 [官方调用示例](https://api-docs.deepseek.com/)：当前 Pro 的 API 名称是 `deepseek-v4-pro`，列出的版本为 DeepSeek-V4-Pro-0813。Chat Completions 是模型请求接口，完整地址为 `https://api.deepseek.com/chat/completions`；SDK 的 base URL 则是 `https://api.deepseek.com`。

不想手动填写地址和模型时，在仓库根目录执行：

```bash
python scripts/configure_api.py --deepseek-pro
```

此预设只询问 DeepSeek 官方 key（已有则回车沿用），自动写入正确地址、`deepseek-v4-pro`、JSON 输出、180 秒超时和非思考模式。故事生成、Director 对话、补图、重写使用同一模型；已有故事目录和数据库配置保留。结束时会发起真实连接检查；未使用真实 key 的自动化测试只能证明请求参数正确。

Pro 同时支持思考与非思考模式。本预设先用非思考模式保持交互和短连接检查直接；仍然是 Pro 模型。要测试思考模式，可在 `.env` 设 `DEEPSEEK_THINKING=enabled`、`DEEPSEEK_REASONING_EFFORT=high` 后重启，并为生成预留足够输出额度。[官方文档](https://api-docs.deepseek.com/guides/thinking_mode/)说明省略 thinking 字段默认开启思考，因此程序会明确发送 enabled 或 disabled。

### DeepSeek 出现 SSL EOF / TLS 连接中断

`UNEXPECTED_EOF_WHILE_READING` 表示 TLS 连接异常中断；仅凭这一条不能确定是代理、网络还是服务端原因。它也不能证明 key 或 JSON 参数有误。客户端现在将这类错误单独报告，默认最多发起两次连接尝试，不再因连接失败反复切换 JSON / 普通模式。图模块也会保留可操作的连接错误提示。

先在 Mac 的仓库根目录检查同一个 Python 环境（不读取 key，不生成故事）：

```bash
.venv/bin/python scripts/diagnose_deepseek.py
```

脚本对比 urllib 默认连接和绕过 HTTP 代理的直连，每次 socket 操作超时 15 秒；始终校验证书。无 key 请求 `/models` 返回 **HTTP 401 是预期结果**，只说明收到了 HTTP 响应。它与带 key 的正式请求返回 401（需检查认证）含义不同。Python 在 macOS 上可能自动读取系统代理，因此 curl 成功不保证 Python 使用相同连接路径。

如果默认连接失败、直连返回 401，临时仅让 DeepSeek 绕过 HTTP 代理再检查真实请求：

```bash
NO_PROXY=api.deepseek.com no_proxy=api.deepseek.com .venv/bin/python scripts/configure_api.py --check
```

如果两个真实 API 检查成功，按 Ctrl+C 停止原 Flask 进程，再用相同设置启动：

```bash
NO_PROXY=api.deepseek.com no_proxy=api.deepseek.com .venv/bin/python -m storygraph.legacy_server
```

这些设置只作用于该进程，不用关闭连接服务器的 SSH 或校园 VPN；它们也不保证绕过 VPN/TUN 路由。如果默认 Python 检查已经返回 401，直接运行 `.venv/bin/python scripts/configure_api.py --check`。若仍报错，请保留诊断输出与错误类型，不要发送 key 或整份 `.env`。

参考：[DeepSeek Chat Completions](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/)、[Python urllib 代理行为](https://docs.python.org/3.11/library/urllib.request.html#urllib.request.ProxyHandler)、[Python SSLEOFError](https://docs.python.org/3.11/library/ssl.html#ssl.SSLEOFError)。

## 3. 启动完整工作流

首次安装完整故事页面（需要 Node.js/npm），在仓库根目录运行：

```bash
cd frontend/interact
npm ci
npm run build
cd ../..
```

然后启动同一个后端：

```bash
source .venv/bin/activate
python -m storygraph.legacy_server
```

打开 http://127.0.0.1:5001/ ：首页显示模型配置、前端安装和故事数量。点击“进入故事工作区”进入 `/playwithoc-live`，或者“打开事件图”进入 `/graph/`。根地址和 favicon 不再返回 404。首页的“配置已读取”不等于模型请求已成功，真实连通性由配置向导检查。

**不要用 `python backend_new/app.py` 代替这条命令**，直接启动原 app 不会挂载图扩展。`/playwithoc` 仍是原演示模式，实际写故事用 `/playwithoc-live`。

修改前端代码的开发者仍可另开终端运行 `cd frontend/interact`、`npm run serve -- --host 127.0.0.1 --port 8080`，访问 http://127.0.0.1:8080/playwithoc-live 。正常本地测试构建一次后只需运行 5001 后端。

如果暂时只测试已有故事的图，可跳过前端构建，直接打开 http://127.0.0.1:5001/graph/ 。生成、补图、重写仍需真实 API。

## 4. 从“现在这篇故事”开始

1. 在原工作区点 **Load Sagas**，选择现有 Saga、Episode，加载时间线。检查正文确实是你已有的故事。
2. 点击右上角 **Event Graph · 图修订**。它会带着当前 Saga、Episode 和分支打开图页面。
3. 从写作页打开时会定位到当前 Beat。直接进入图页面时，点右上角 **故事管理**，选择故事和分支，再点 **导入当前故事快照**。图工作副本与原故事分开保存。
4. 如果显示缺少部分依赖，打开 **故事管理**，点 **补建 / 校验语义图**。该步骤调用模型补充前提、效果、事件引用、地点和关键事件，逐事件检查；保持正文、事件 ID、顺序不变。失败不会保存半成品。
5. 先检查人物、地点、关键事件和依赖边是否合理。新生成的 Beat 已请求附带 `graph_contract`，但字段完整不等于语义一定正确；也可以用此按钮重查。
6. 选中一个事件，点 **修订 Beat**，在“用自然语言提出修改”中输入要求，点 **由模型同步修改正文和契约**。这会同时提出文本和图字段的修改，再计算影响范围。
7. 检查“必须修复”“建议复核”、前后路径和权重。双向模式检查前文引用；它不会凭空制造过去的证据。
8. 点 **模型重写并验证**，查看重写候选和图状态；满意后点 **提交修订**。此时仅保存到图工作区。
9. 打开 **故事管理**，点 **应用已保存修订到原故事**。系统检查源故事是否自导入后发生变化，建立完整 episode 备份，然后把当前分支的修订写回已有 Beat。
10. 回原工作区刷新时间线，再使用原来的生成/继续/Finalize 流程。应用后的图状态会进入后续生成上下文。

直接手动改正文时，请同步改“结构化契约”；系统不会确定性地从任意文本改动猜出所有事实变化。

## 5. 不用模型，先测图算法

在图页面打开 **故事管理**，依次选择案例、**载入案例**、**分析改动范围**。

| 案例 | 应出现的结果 |
|---|---|
| 跨人物传播 | e2、e4 必改；e4 无共同人物，仍通过事实依赖被找到 |
| 独立来源阻断传播 | 只有 e2 必改；e4 有替代来源，可能复核但不强制重写 |
| 同一关键事件的前后引用 | 改地点后，e0 的预示和 e4 的回忆都被定位 |

这些是手工案例，不是对你真实故事质量的实验结论。未补图的旧故事只具备部分关系，不能把“没有查出影响”解释为“完全不受影响”。

自动检查：

```bash
python -m unittest discover -s tests -v
PYTHONPATH=backend_new:. python -m unittest discover -s backend_new/tests -p test_demo_workspace_service.py -v
python scripts/verify_baseline.py
python scripts/evaluate.py
```

## 6. 保留的主要 API

| 操作 | 路径 |
|---|---|
| 创建 / 查询 OC | POST `/oc/create`、`/oc/query_all` |
| 创建 / 查询世界 | POST `/world/create`、`/world/query` |
| 初始化故事 | POST `/episode/init` |
| 生成 Beat | POST `/subepisode/init` |
| 推进回合 / 接受成文 | POST `/subepisode/turn_constrained`、`/subepisode/finalize_story` |
| 原版重写 / 接受 / 拒绝 / 分支 | POST `/api/v1/director/rewrite_story`、`accept_revision`、`reject_revision`、`branch` |
| 查看原时间线 | GET `/api/v1/director/timeline` |
| 列出 / 导入现有故事 | GET `/api/legacy/episodes`、POST `/api/legacy/import` |
| 图工作区操作 | POST `/api/projects/{id}/annotate`、`propose`、`preview`、`rewrite`、`commit`、`publish` |

图写入 API 需携带从 `/api/config` 返回的 `X-Workspace-Token`；网页自动处理。原接口的响应封装保持不变。

## 当前边界与测试反馈

- 原生成接口现在在同一个模型响应中请求正文和图契约；不合格契约会被标记为待补建。实际模型能否稳定生成正确图，仍需实测。
- 应用回源只支持已导入的既有 Beat。新增情节请在原工作区生成，再重新导入；图实验室中的独立新事件暂不映射成原工作区新 Beat。
- 导入分支会包含其祖先；祖先锁定，避免改一个分支时改掉主线。图工作区的独立分支不能直接覆盖源分支。
- 应用前的备份在 `sagas/.graph-backups/<编号>`。普通写入失败会恢复备份；多文件写入并非跨进程或断电级原子事务。恢复备份时先停服务，使用完整 episode 目录并重新导入图。
- 真实 LLM、真实 Neo4j 和浏览器点击流程尚未完成联合实测。已验证范围见 `validation.md`。

测试时可记录：原故事与目标 Beat、修改指令、你认为该改哪些事件、系统找到哪些、漏改/多改、模型是否改坏无关正文、应用后原工作区是否正确显示。请勿在反馈中包含 API key。
