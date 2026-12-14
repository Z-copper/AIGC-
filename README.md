# AI 漫剧自动化生产平台

把「一个选题 → 一集成片」做成可校验、可回滚、可计价的流水线。
Java 管状态与预算，Python 管内容生产，两边只靠三个信封通信。

**当前状态：第二期完成**——16 个文本环节真调 DeepSeek（含剧本审稿），
另有 8 个环节是确定性实现（资产登记 / 锚点校验 / 时长排布 / 判据检查 / 道具账本 / 费用预估 / 预算预占 / 对账），
合计 24 / 34 有真实实现；剩余 10 个要真实算力（三视图、首帧、出片、配音、剪辑等），第三期接。

---

## 目录结构

```
AIGC漫剧自动化/
├── frontend/                  前端（React 18 + Vite 5 + TS 5）
│   ├── src/pages/             13 条路由对应页面
│   ├── src/components/        顶栏 / 阶段栏 / 检查栏骨架
│   ├── src/api/               控制面 API 封装
│   ├── src/styles/theme.css   视觉唯一来源（所有页面只准用这里的类和变量）
│   └── Dockerfile, nginx.conf
├── backend/
│   ├── java/                  Java 后端：工作流控制面（Spring Boot 3.3 / Java 17）
│   │   ├── src/main/java/com/comic/controlplane/
│   │   │   ├── api/           对外 HTTP 层，按业务类别分包
│   │   │   │   ├── common/      统一返回 ApiResponse、业务异常 ApiError、全局异常处理
│   │   │   │   ├── project/     项目：ProjectController + ProjectService
│   │   │   │   ├── story/       剧本：StoryController + StoryService
│   │   │   │   ├── cast/        角色定妆：CastController + CastService
│   │   │   │   ├── run/         运行与调度：RunController + RunService + RunScheduler
│   │   │   │   ├── dispatch/    AgentDispatcher：起 agent 子进程、算幂等指纹
│   │   │   │   ├── admin/       后台：AdminController + 技能块 SkillBlockService
│   │   │   │   └── view/        读模型：UserViewController + UserViewService
│   │   │   ├── state/         7 态状态机 + 事件类型
│   │   │   ├── dag/           DAG 节点与注册表
│   │   │   ├── envelope/      任务信封 / 结果信封 / 产物引用
│   │   │   ├── repo/          运行与步骤读写
│   │   │   ├── budget/        积分预占 / 实扣 / 释放 + 媒体网关调用
│   │   │   └── config/        SQLite 自动建表、CORS、配置
│   │   ├── src/main/resources/workflow.dag   34 环节 / 9 道人工门 / 每步预占积分
│   │   └── pom.xml, mvnw, Dockerfile
│   └── python/                Python 后端
│       ├── agent_runtime/     内容生产运行时（Pydantic v2 + LangGraph）
│       │   ├── runtime.py     子进程入口：stdin 收任务信封 / stdout 回结果信封
│       │   ├── envelope/      三个信封的 Python 模型（字段与 Java 逐一对应）
│       │   ├── graph/         通用子图：路由 → 写作 → 机判 → 复核 → 修订 → 打包
│       │   ├── prompts/       15 份环节提示词（带 front-matter，改行为不必改代码）
│       │   ├── judges/        可机判的判据（按 stepKey 精确挂载）
│       │   ├── agents/        分环节 Agent、15 个输出契约、封闭词表、mock 样例
│       │   └── assembler/     规则块装配与预算裁剪
│       ├── tests/             契约与提示词回归测试（离线，不花钱）
│       ├── media_gateway/     出片侧网关（FastAPI:8001）
│       │   ├── app.py         计价 / 提交生成 / 对账
│       │   └── providers/     IMAGE/VIDEO/AUDIO/EDIT 四通道抽象 + Mock 实现
│       ├── eval_runner/       评测套件与回归门（cases.json）
│       ├── mcp_server/        把平台能力暴露成 MCP 工具（stdio JSON-RPC）
│       └── requirements.txt
├── db/schema.sql              26 张表（24 张原设计 + projects + asset_review）+ 触发器 + 价表种子
├── skills/L1/                 规则块（带 YAML front-matter）
├── docs/PLAN.md               分期规划、口径、与原资料的差异清单
├── docs/proto/                原型参考截图与主题实物页
├── scripts/                   一键启动脚本
└── docker-compose.yml         装了 Docker 才用；本地默认三进程直跑
```

`api/` 分包约定：一个业务聚合一个包，Controller 与其唯一的 Service 同包；跨包协作只走 `common`（返回体 / 异常）和 `dispatch`（派发器）；新类不要再直接放进 `api` 根包。

## 本地启动

先准备一次环境：

```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/python/requirements.txt
cd frontend && npm install && cd ..
```

然后一键起三个进程：

```bash
bash scripts/start.sh          # Git Bash / WSL
launchers\start-all.bat        # Windows：双击即可，三个服务各开一个窗口
launchers\status.bat           # 看三个服务是否活着（HTTP 级检查）
launchers\stop-all.bat         # 一键全停（按端口杀进程）
```

Windows 启动器集中在 `launchers/` 目录，详细说明见 `launchers/README.txt`。
每个服务跑在独立窗口里，关掉那个窗口就是停掉那个服务，与编辑器/会话完全解耦。

| 服务 | 地址 | 说明 |
|---|---|---|
| 前端 | http://localhost:5173 | 13 条路由 |
| 控制面 | http://localhost:8080/api/runs | Spring Boot + SQLite WAL |
| 媒体网关 | http://localhost:8001/health | FastAPI，全 Mock Provider |

日志在 `logs/`，产物文件在 `.artifacts/`，库文件在 `db/app.db`。

## 跑一遍最小链路

```bash
# 1. 建项目（项目库页读的就是这里）
curl -X POST localhost:8080/api/projects -H "Content-Type: application/json" \
  -d '{"name":"深夜便利店","topic":"都市奇幻·凌晨三点的预言短信","episodeCount":12,"budgetPerEpisode":600}'

# 2. 建运行：会自动开跑，一路跑到第一道人工门，不用再手动派发
curl -X POST localhost:8080/api/runs -H "Content-Type: application/json" \
  -d '{"stage":"STORY","projectId":1,"budgetCredit":600}'

# 3. 看跑到哪了（建完等 5 秒左右）
curl localhost:8080/api/runs/<runNo>

# 4. 人工门放行：放行后自动续跑到下一道门，也不用再派发
curl -X POST localhost:8080/api/runs/<runNo>/gates/story.outline/decision \
  -H "Content-Type: application/json" -d '{"decision":"APPROVE","comment":"可以"}'

# 5. 项目库：进度、环节数、花费都来自数据库
curl localhost:8080/api/projects
```

自动推进有三个触发点：**建运行、人工门决策、调高预算**。其余情况（比如服务重启后想接着跑）
调一次 `POST /api/runs/{runNo}/dispatch` 即可，它同样会一路跑到停下的原因出现为止。

## 自检

服务起来之后，跑一遍接口冒烟（正常路径 + 各种错路，共 21 条断言）：

```bash
.venv/Scripts/python.exe scripts/smoke_test.py
```

分环节 Agent 与输出契约的离线检查（不联网、不花钱）：

```bash
.venv/Scripts/python.exe backend/python/tests/test_contracts.py                    # 16 条契约测试
.venv/Scripts/python.exe backend/python/agent_runtime/runtime.py --check-prompts   # 15 份提示词自洽
.venv/Scripts/python.exe scripts/chain_check.py --offline                          # 14 环节装订
```

想真跑一条文本链（会花 token，约 4 分钟）：

```bash
LLM_MODE=real .venv/Scripts/python.exe scripts/chain_check.py
```

前端另有两项离线检查：

```bash
cd frontend
npm run typecheck     # 类型
npm run check:render  # 13 条路由真渲染一遍
npm run snapshot      # 生成 docs/preview/ 静态快照，可直接看版式
```

## 版本控制

两个远程仓库，`main` 分支保持一致：

| 远程名 | 地址 |
|---|---|
| `github` | https://github.com/Z-copper/AIGC-.git |
| `gitee` | https://gitee.com/Z_Cu/aigcmanjuzidonghua.git |

```bash
git add -A && git commit -m "feat: ..."
git push github main
git push gitee main
```

仓库里不含 `node_modules`、`target`、`.venv`、`db/*.db`、`.artifacts`、`logs`，
也不含 `docs/proto` 下的第三方参考截图（版权原因，仅本地留存）。

## 当前边界（别误解）

- **文本模型已接真（第二期）**：`LLM_MODE=real` + 系统变量 `DEEPSEEK_API_KEY` 即可让市场、故事两个阶段
  真调 DeepSeek，正文是真内容；不设这两个就是全 Mock，不联网不花钱。
  出图出片仍是 Mock，第三期接。
- **token 怎么查**：每个环节成功/失败都会落一条 `LLM_USAGE` 事件（模型、输入输出 token），
  预算接口 `GET /api/runs/{runNo}/budget` 返回 `llmTokens` 累计值。积分是业务计价单位（每环节定额），
  token 是真实用量，两者分开记、不硬折——因为折算成整数积分要么全 0，要么高估几十倍。
- **预算真的会扣**：DAG 第 5 列是每步预占积分，派发前预占、成功后实扣、失败释放；
  媒体阶段按 media-gateway 报价预占并真下单（Provider 仍是 Mock）。钱不够会刹车并返回 409，
  可以用 `POST /api/runs/{runNo}/budget` 调高上限后接着跑，绝不超支硬跑。
- **判据 145 条**：原资料 138 条 + 本项目自补 7 条（确定性环节的「算得对不对」）。
  BLOCK / WARN 分级：结构错误打回，风格建议只留痕；需要看图的约 30 条标三期。
- **评测 254 条**：20 套（判据反例 138 / 正例 20 / 任务矩阵 96），
  DEV 203 / HOLDOUT 51 按 case_code 哈希稳定分层；`scripts/sync_eval_cases.py` 落库，
  `python -m eval_runner.runner` 跑一次就写 eval_run / eval_result，回归门全绿才放行。
- **只出引用不拉正文**：下游靠 `ref://类型/run/步骤` 拿上游产物，库里不存正文。
- **单写者**：只有控制面写 SQLite（连接池收敛为 1，WAL + busy_timeout），
  Python 侧只写产物文件，不抢写锁。

## 与原资料的差异

见 `docs/PLAN.md` 的「与原资料的差异」一节，逐条写明补的 `projects` 表、
封面来源、派发接口、13 条路由的最终划分，以及为什么这么改。
