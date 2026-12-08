# AI 漫剧自动化生产平台 · 复现工程分期规划

> 本文件是整个复现工程的总规划。范围、里程碑、验收标准以本文件为准；
> 有调整先改本文件，再改代码。

## 一、总体安排

原项目规模：Python 49,718 行 + Java 44,259 行 + 前端 25,262 行，4 阶段 30 多个环节、其中 9 个人工门，
138 条机械判据，20 套 / 254 条评测样本，124 个 API，13 条前端路由。

复现分三期：

| 期 | 目标 | 是否接真模型 | 是否花钱 |
|---|---|---|---|
| 第一期 | 搭整体框架：工作流、信封、状态机、各模块骨架，全程 Mock 跑通 | 否 | 否 |
| 第二期 | 文本类内容接真实 DeepSeek；补齐评测与回归门；完善规则块 | 是（仅文本） | 是（按 token 计费，费用低） |
| 第三期 | 出图、出片接真实平台；补齐机械判据；真实出片与成本对账 | 是 | 是（积分，费用高） |

已确认的前提：

- 技术栈用本机能跑的稳定版：Java 17 + Spring Boot 3.3.x、Python 3.13、Node 22 + React 18 + Vite 5、SQLite WAL。
- 本机未装 Maven 和 Docker。Java 用 Maven Wrapper；第一期三个进程在本机直接运行；`docker-compose.yml` 只作备用。
- 第一期全程 Mock。DeepSeek 的 key 留到第二期，通过 `LLM_MODE=real` 切换。

## 二、每个里程碑的固定做法

每个里程碑都按同一套流程走：

1. 先出设计要点，由你确认后才写代码。
2. 联网查证：对标仓库、官方 API 文档、框架最佳实践。
3. 写代码。
4. 打开本地服务验证，截图给你看。

两个 skill 在每个里程碑里的分工：

- using-superpowers：管「怎么干」。动手前先确认设计；出问题时先定位原因再改。
- browsing：管「查什么、怎么验」。查文档和对标项目；打开本地页面验证。

## 三、第一期：整体框架

### 里程碑与当前进度

| # | 里程碑 | 查证内容 | 需要你配合的事 | 状态 |
|---|---|---|---|---|
| 1 | 项目骨架 + 建表脚本 + Docker 备用配置 + README | 无 | 无 | 已完成 |
| 2 | Java 控制面：7 态状态机、三个信封、人工门、5 个接口、子进程派发 | Spring Boot 3.3 + SQLite WAL 单写者 | 确认节点清单 | 已完成 |
| 3 | Python agent-runtime：子进程入口、信封校验、LangGraph 子图、规则块装配 | LangGraph API、DeepSeek 文档 | 确认子图节点；确认装配预算 | 已完成 |
| 4 | Python media-gateway：Provider 抽象、计价、任务提交、对账 | 即梦 Seedance、词元 Seedream 文档 | 确认四通道划分；确认 Mock 单价 | 已完成 |
| 5 | 评测骨架 + 示例规则块 + MCP 占位 | 对标仓库、短剧工艺标准 | 确认规则块来源与许可 | 已完成 |
| 6 | React 前端：13 路由、阶段栏、镜头表 | 前端实践、对标工作台 | 确认 13 条路由清单 | 已完成 |
| 7 | 端到端联调：三进程跑通演示链路 | 无 | 本机启动三个进程，看一遍演示链路 | 进行中 |

### 目录结构（按前后端分层）

代码按「端」分层，不按模块平铺：

```
frontend/            前端
backend/java/        Java 后端（控制面）
backend/python/      Python 后端（agent_runtime / media_gateway / eval_runner / mcp_server）
db/  skills/  docs/  建表脚本、规则块、规划与原型
```

同层的每个服务各有自己的入口文件（`runtime.py` / `app.py` / `runner.py` / `server.py`），
互相之间只走信封和 HTTP，不跨目录 import 业务代码。

里程碑 2 已确认的设计：

- 状态机转移按已出示的图实现。
- 控制面先做 5 个接口：`POST /api/runs`、`POST /api/runs/{runNo}/dispatch`、
  `POST /api/runs/{runNo}/gates/{stepKey}/decision`、`GET /api/runs/{runNo}/timeline`、`GET /api/runs/{runNo}`。
- 工作流按原项目规模做：30 多个环节，其中 9 个人工门。节点清单见下一节，待你确认。

### 工作流节点清单（我起草的，待你确认）

原项目资料只写了「30 多个环节、9 个人工门」，没有列出完整清单。下面是按资料里的业务流程图、
接口示例和各模块流程图里的步骤名起草的版本，共 34 个环节，其中 9 个人工门（表中标「门」）。

人工门是挂在环节上的标记，不是独立环节。到人工门的环节跑完后停下，等你确认或打回。

| 阶段 | 环节 | 说明 |
|---|---|---|
| MARKET 市场分析 | market.topic | 选题拆解 |
| | market.trend | 题材趋势分析 |
| | market.competitor | 对标作品拆解 |
| | market.audience | 受众与卖点分析 |
| | market.positioning | 定位建议 |
| | market.report（门 1） | 市场分析报告，你确认方向 |
| STORY 故事开发 | story.premise | 故事前提 |
| | story.outline（门 2） | 故事大纲 |
| | story.episodes（门 3） | 分集拆分 |
| | story.world | 世界观与场景设定 |
| | story.characters | 角色设定 |
| | story.props | 道具清单 |
| | story.script（门 4） | 剧本 |
| | story.review | 剧本语义评审 |
| BOARD 分镜与资产 | board.assets | 登记角色、场景、道具档案 |
| | board.anchor-check | 锚点引用校验 |
| | board.refimage（门 5） | 角色三视图定妆图 |
| | board.storyboard（门 6） | 分镜稿 |
| | board.timing | 时长排布 |
| | board.judge | 分镜判据检查 |
| | board.revise | 只重写被打回的镜头 |
| | board.props | 道具三态账本核对 |
| | board.firstframe | 镜头首帧图 |
| MEDIA 媒体生成 | media.estimate（门 7） | 费用预估，你确认预算 |
| | media.reserve | 预算预占 |
| | media.sample（门 8） | 先出 1 个样片，你确认后才出全量 |
| | media.sample-check | 样片身份比对 |
| | media.render | 全量出片 |
| | media.identity | 逐镜身份比对 |
| | media.redo | 漂移镜头重出 |
| | media.audio | 配音与字幕 |
| | media.edit | 剪辑合成，烧 AIGC 标识 |
| | media.final（门 9） | 成片预览 |
| | media.reconcile | 实扣与预估对账 |

如果你有原项目的完整节点清单，直接给我，我按原清单替换。

### 原项目资料中列出的 15 个接口

| 接口 | 用途 | 安排在哪个里程碑 |
|---|---|---|
| `POST /api/runs` | 创建运行 | 2 |
| `GET /api/runs/{runNo}` | 运行详情 | 2 |
| `POST /api/runs/{runNo}/dispatch` | 派发就绪环节（我补充的） | 2 |
| `POST /api/runs/{runNo}/gates/{stepKey}/decision` | 人工门确认或打回 | 2 |
| `GET /api/runs/{runNo}/timeline` | 运行时间线 | 2 |
| `POST /api/storyboards/compile` | 剧本转分镜 | 3 |
| `POST /api/storyboards/{storyboardId}/revise` | 只修订被打回的镜头 | 3 |
| `GET /api/storyboards/{storyboardId}/violations` | 查判据违规 | 3 |
| `POST /api/storyboards/{storyboardId}/props` | 道具三态账本核对 | 3 |
| `GET /api/assets/characters` | 角色资产列表 | 3 |
| `POST /api/shots/{shotId}/identity-check` | 镜头身份比对 | 4 |
| `POST /api/runs/{runNo}/media/estimate` | 出片费用预估 | 4 |
| `POST /api/runs/{runNo}/media/submit` | 提交出图出片 | 4 |
| `POST /api/runs/{runNo}/reconcile` | 对账 | 4 |
| `POST /api/evals/runs`、`GET /api/evals/runs/{evalRunId}/report` | 发起评测、看报告 | 5 |
| `GET /api/skills/assemble/preview`、`GET /api/skills/blocks/{blockCode}` | 规则块装配预览、看规则块 | 5 |

说明：`dispatch` 是我加的，原资料里没有。原因是第一期 Agent 返回的是 Mock 结果，
需要有一个入口来触发「派发并处理结果」，方便演示和验证。

接口统一返回格式：`{"code": 0, "msg": "ok", "data": {...}}`。

### 已查到的对标仓库

| 仓库 | 参考价值 |
|---|---|
| xeronsh/openOii | LangGraph 多智能体漫剧平台；FastAPI + React + SQLite，技术栈接近 |
| partjava/VideoAgent | 12 步流水线、断点续传、单镜精修、三通道独立路由 |
| fandongxu056-prog/ai-comic-studio | 四阶段多智能体流水线，LangGraph + Pipeline 混合架构 |

### 已确认的真实 API 形状（第一期 Mock 按此形状实现）

| 能力 | 接口 | 要点 |
|---|---|---|
| 文本（DeepSeek） | OpenAI 兼容 `https://api.deepseek.com`，`/chat/completions` | 模型 `deepseek-v4-flash`、`deepseek-v4-pro`；`deepseek-chat` 于 2026-07-24 废弃 |
| 图片（词元 Seedream） | `POST /v1/images/generations` | 参数 model、prompt、size、response_format、watermark；支持图生图与多参考图 |
| 视频（即梦 Seedance） | 创建任务 `POST .../contents/generations/tasks`，再轮询任务 | 异步任务制；时长 4~15 秒；支持首帧、首尾帧；`return_last_frame` 返回尾帧，可用于尾帧链 |

说明：视频接口的具体域名在不同服务商文档中不一致（火山方舟、金山云、第三方聚合），第三期接入前需要以你实际开通的服务商文档为准。

### 第一期验收标准

1. 三个进程能在本机启动。
2. 演示链路跑通：新建运行 → 派发 → Agent 返回 Mock 结果 → 事件落库 → 到人工门停下 → 确认 → 继续 → 时间线可见。
3. 同一任务重复投递，事件表里不出现第二条记录。
4. 全程不调用真实模型，不产生费用。

## 四、第二期：文本内容接真模型

| # | 里程碑 | 需要你配合的事 |
|---|---|---|
| 1 | 市场分析、故事开发两个阶段的 Agent 接真实 DeepSeek | 提供 DeepSeek key；确认单次任务的 token 上限 |
| 2 | 分镜规格引擎完善：封闭枚举、时长求解器 | 确认单镜时长区间与总时长区间 |
| 3 | 补齐评测样本与回归门 | 确认样本来源与开发集、验收集的划分 |
| 4 | 补齐规则块 | 提供你手上的规则资料，并确认许可 |

## 五、第三期：出图出片与判据

| # | 里程碑 | 需要你配合的事 |
|---|---|---|
| 1 | 出图接 Seedream：角色三视图、镜头首帧 | 提供火山方舟 key 与积分额度；确认服务商接口文档 |
| 2 | 出片接 Seedance：样片、全量、尾帧链 | 确认单集预算上限 |
| 3 | 本地视觉与音频工具：人脸比对、语音识别、字幕 | 确认本机是否允许安装这些工具 |
| 4 | 补齐 138 条机械判据（分镜 70 / 资产 32 / 剧本 23 / 分集 13） | 确认每条判据对应的事故来源 |
| 5 | 真实出片、成本对账、崩溃恢复验证 | 确认可用于验收的选题 |

## 六、与原资料的差异

复现时对原资料做的补充和改动，逐条列在这里，避免后面分不清哪些是原设计、哪些是我加的。

| 改动 | 原因 |
|---|---|
| 新增 `projects` 表 | 原资料 `wf_run.project_id` 引用项目，但没有项目表，也没有封面字段。不改就没法做项目列表页 |
| `wf_event` 增加 `remark` 列 | 人工打回的意见要带给 Agent 做定向修订，原表没有地方存 |
| 新增 `POST /api/runs/{runNo}/dispatch` | 原资料没有这个接口。第一期 Agent 返回 Mock 结果，需要一个入口触发派发并处理结果 |
| 状态机事件增加 `GATE_APPROVE`、`GATE_REVISE` | 原资料只有 5 类事件。人工门的放行和打回本身也要留痕，否则状态变化无法回溯 |
| 项目封面取成片首帧 | 原资料未定义封面来源。出片前为空，前端用色块加项目名首字占位 |
| 13 条路由由我们定义 | 原资料只写「13 条前端路由」，没列 URL。按 PRD 的阶段分页拆成 10 条用户端 + 3 条管理端，见下节 |
| 预算预占放在控制面，media-gateway 不写主库 | SQLite 只能有一个写者。两个进程同时写会互相阻塞，所以网关只做计价/提交/对账，预算令牌由控制面写 |
| 评测用例第一期只有 4 条 | 原资料 254 条。第一期只留能验证「初审→打回→修订→通过」闭环的 4 条，其余第二期从 eval_case 表接 |
| 新增 `asset_review` 表 + 人物审查接口 | 原资料只有「人工门」这一层，没有「逐个角色确认外观」的粒度。要让用户先看人像再决定，必须给每个角色单独留结论 |
| 人物审查按轮次记，不跨轮沿用 | 定妆图重出后角色可能已变，沿用上一轮的「通过」会让改过的形象混过去。所以按 `(run, 角色, 轮次)` 落结论 |
| `board.refimage` 这道门加了前置校验 | 只要还有角色没过审，整门放行直接 409。否则「确认人物」这一步是空的 |
| 新增事件 `RECOVER` | 原资料只有 5 类事件。进程在「已派发、未回执」时被杀，环节会永远停在 RUNNING；靠 RECOVER 把它捡回 READY 重跑 |
| 判据第一期是 7 条，不是 4 条 | 分镜 4 条 + 市场/故事/媒体各 1 条。先前文档与后台页写「4 条」是错的，已按实现改正 |
| DAG 定义加第 5 列「单步预占积分」 | 原资料只定义了环节与门，没有单价。要让预算能真扣，每一步得有个预占额；媒体阶段写 0，以网关报价为准 |
| 新增 `POST /api/runs/{runNo}/budget` 调额、`GET` 查预算 | 刹车后必须有解除手段，否则跑不动也没法救。原资料只有「预算与额度」这个功能名，没给接口 |
| 新增 `BUDGET_RESERVE/COMMIT/RELEASE/BRAKED/TOPUP` 事件 | 钱的变化也要能回放，否则对账时说不清哪一步花了多少 |
| 控制面真调 media-gateway | 原设计里网关是媒体生成的唯一入口。第一期把 MEDIA 阶段的报价与下单接上（Provider 仍是 Mock），三进程才真正在主链路上 |

### 13 条路由（第一期定稿）

| # | 路由 | 页面 | 端 | 有右检查栏 |
|---|---|---|---|---|
| 1 | `/projects` | 项目列表 | 用户 | 否 |
| 2 | `/projects/new` | 新建选题 | 用户 | 否 |
| 3 | `/runs/:runNo/workbench` | 创作工作台（总览 + 人工门操作） | 用户 | 是 |
| 4 | `/runs/:runNo/market` | 市场分析报告 | 用户 | 是 |
| 5 | `/runs/:runNo/story` | 故事、分集大纲、剧本 | 用户 | 是 |
| 6 | `/runs/:runNo/board` | 分镜表（镜头表） | 用户 | 是 |
| 7 | `/runs/:runNo/assets` | 资产与三视图 | 用户 | 是 |
| 8 | `/runs/:runNo/media` | 费用预估、样片、全量出片 | 用户 | 是 |
| 9 | `/runs/:runNo/final` | 成片播放与账单 | 用户 | 是 |
| 10 | `/runs/:runNo/timeline` | 运行时间线 | 用户 | 是 |
| 11 | `/admin/budget` | 预算与额度 | 管理 | 否 |
| 12 | `/admin/rules` | 规则块与判据 | 管理 | 否 |
| 13 | `/admin/evals` | 评测与对账 | 管理 | 否 |

## 七、视觉规范（唯一来源）

文件：`frontend/src/styles/theme.css`。13 个页面全部引用它，页面里不准出现颜色值和字号值。

**风格基准：青枫 Wind Comic**（用户指定）。只有这一套主题，不写暗色/亮色分支。

- 底色近黑三档（`--bg #0a0a0c` / `--surface` / `--surface-2`），描边两档灰。
- 主色是青枫金 `--accent #e5b453`：主按钮、当前导航、进度条、SCORE 分数都用它。
- 状态 4 种：成功绿、警示金、危险红、信息蓝。
- 字号 6 档（11/12/13/14/16/26），字重只有 400 / 600。
- 圆角：卡片 14、控件 10、标签胶囊。
- 页面骨架：**左侧导航 196px（分组 + 金色左竖线选中）+ 主区**；运行内主区再分
  「四阶段栏 180px + 内容 + 检查栏 268px」。项目库与后台页没有运行上下文，不带阶段栏。
- 页面头部统一：小标签（金色大写）+ 26px 标题 + 12px 副标题 + 右侧动作按钮。
- 项目库用卡片网格：封面区（出片前渐变占位）+ 右上状态角标 + 左下「N 镜」+ 底部 SCORE。
- 筛选用胶囊标签：选中金色实底，未选描边，右侧带两位计数。

规范实物见 `docs/proto/theme.html`（由 `theme.css` 内联生成，改样式要改 CSS 后重新生成）。

## 八、原型与页面的文档口径
以下来自原资料第 5.1 节「产品原型 PRD」和第 1.2 节功能清单，是原型必须遵守的结构，
不是我拟的方案。

页面结构（PRD 原文口径）：

- 首页是项目列表，点「新建」填选题、题材和每集时长。
- 进入项目后，**左侧是四个阶段的进度条**；哪一步在等你确认，亮黄灯。
- 市场分析页给一份报告，看完点确认。
- 故事页能看到梗概、人物、分集大纲和剧本，每一块都能打回并写意见。
- 分镜页是**一张镜头表**，每行一个镜头；被打回的镜头标红，鼠标悬停看原因和改法。
- 资产页看角色三视图、场景图、道具清单，不满意可以重出。
- 出片页先看预估积分，再点「出样片」，样片满意点「全量出片」。
- 成片页在线播放、下载，旁边是账单：预估多少、实扣多少、每镜多少。
- 后台有评测中心和规则块管理，给维护的人用。

用户端 9 项功能（原资料 1.2.1）：项目与选题、市场分析、故事开发、分镜工作台、
角色与场景资产、样片确认、成片预览与下载、费用面板、运行时间线。

管理端 7 项功能（原资料 1.2.2）：流程模板管理、预算与额度、质量规矩管理、
行业知识管理、评测中心、对账中心、运行审计。

说明：原资料只写了「13 条前端路由」，没有逐条列出路由名。上面是功能清单，
不是精确到 URL 的路由表；路由名需要我们自己定。

已作废的早期方案：我曾按「三栏统一工作台」（左环节列表 + 中内容 + 右预算）画过原型，
与 PRD 的「阶段分页 + 左侧阶段进度条」不一致，以 PRD 为准。

## 九、已决定的事项

- 分三期，按第一节执行。
- 第一期工作流用第三节列出的 34 个环节、9 个人工门。这是我起草的版本，不是原项目的原始清单。
- 状态机转移按已出示的图实现；人工门是挂在环节上的标记。
- 控制面 5 个接口在里程碑 2 完成；其余接口分到对应里程碑完成。
- 每个里程碑先出设计、你确认后再写代码。

## 十、待你决定的事项

暂无。

## 十一、第一期已完成并验证的事

| 项 | 验证方式 | 结果 |
|---|---|---|
| 建表脚本 | 内存库执行两次 | 26 张表 + 触发器，可重复执行 |
| Java 编译 | `mvn package` | 21 个源文件编译通过，出可执行 jar |
| 控制面接口 | 起服务后跑建运行→派发→门决策→时间线 | 6 环节展开，5 步成功停在门，放行后状态 SUCCEEDED，时间线 19 条事件 |
| 跨进程信封 | 控制面 `AGENT_RUNTIME_MODE=subprocess` 拉 Python | `.artifacts/<runNo>/` 下生成 6 个产物文件，回执落库 |
| agent-runtime | `runtime.py --selftest` | 初审判据 4/4 中 2 条不过 → 定向修订 → 第二轮通过 |
| media-gateway | 四个接口各调一次 | 计价 546 积分、提交 2 镜视频、对账差额 +6 |
| 评测 | `eval_runner/runner.py` | 4/4 通过，回归门 PASS |
| MCP 骨架 | stdio 发 initialize / tools/list | 返回 4 个工具 |
| 前端 | `tsc --noEmit` + `vite build` + 起 5173 | 类型无错，51 模块打包通过，13 条路由均返回 200，`/api` 代理到控制面正常 |
| 页面真渲染 | `npm run check:render`（服务端渲染 13 条路由） | 13/13 渲染出内容，非空壳 |
| 打回修订闭环 | STORY 运行到 story.outline 后打回 | revisionNo 0→1、重新派发、人工意见写进产物 `_meta.humanComment`、时间线有 GATE_REVISE |
| 幂等 | 同一运行连派两次 | 事件数不变（9 条），同一 taskId 不重复投递；不同修订轮次是新 taskId |
| 人物外观审查闭环 | BOARD 运行派发到 `board.refimage` 门 | 出 2 个角色（反派第 0 轮缺背面）；未审就整门放行被 409 拦下；打回后重出补上背面；重出后结论重置为待审；逐个确认后整门放行成功；`asset_review` 按 `(run, 角色, 轮次)` 落 8 条记录 |
| 崩溃恢复 | 人为把环节改成 RUNNING 再派发 | 修复前：永远僵在 RUNNING、next 为空、派发 0；修复后：记 RECOVER 事件、退回 READY 重跑，运行一路推进到下一道门 |
| 接口错路 | `scripts/smoke_test.py`（21 条） | 全过：非法 stage/预算 0 → 400，不存在运行 → 404，非门决策 → 400，门已放行再决策 → 409，未出图审人物 → 409，打回不带意见 → 400 |
| `mvnw` 可用性 | 直接执行 `./mvnw -v` | 会自动下载 Maven 3.9.9 到 `~/.m2/wrapper` 并运行成功，README 的写法能照抄 |
| 预算实扣 | MEDIA 阶段跑到底 | 预估门报价 546 但预占 0（只报价）；样片实扣 64、全量 448、配音 56、剪辑 14，合计 582，与 `wf_run.spent_credit` 一致 |
| 预算刹车不超支 | 上限设 100 跑 MEDIA | 样片 64 通过；全量要 448 时被 409 拦下，预算仍是 64 未超支；调额到 600 后继续跑完，实扣 582 |
| 网关真在主链路上 | MEDIA 阶段每一跳 | 报价走 `/api/estimate`，样片/全量/配音/剪辑走 `/api/generate`，返回的积分就是实扣额 |

## 十二、原项目资料位置

- 项目表述文档：`D:\xwechat_files\wxid_9rwj20obrqdu22_741e\msg\attach\9e20f478899dc29eb19741386f9343c8\2026-12\Rec\55819fa7980bdbb6\F\1\秦莉杭-AI漫剧自动化生产平台-项目表述（自.html`
- 面试版展示：同目录下 `F\6\漫剧平台-项目展示-面试版.md`
