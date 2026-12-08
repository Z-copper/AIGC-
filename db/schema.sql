-- =====================================================================
-- AI 漫剧自动化生产平台 · 数据库 Schema（SQLite WAL 适配版）
-- ---------------------------------------------------------------------
-- 原项目表设计按 MySQL 规范编写，本文件按 SQLite(WAL) 落地，字段语义一致。
-- 类型映射：BIGINT/INT/TINYINT -> INTEGER；VARCHAR/CHAR/MEDIUMTEXT -> TEXT；
--          JSON -> TEXT(配合 json_extract)；DECIMAL -> REAL；DATETIME -> TEXT。
-- update_time 的 ON UPDATE 语义用 AFTER UPDATE 触发器模拟。
-- 单写者：只有 control-plane(Java) 写状态库；Python 侧只写产物文件。
-- =====================================================================

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
PRAGMA synchronous = NORMAL;

-- =====================================================================
-- 项目表（复现补充）：原资料中 wf_run.project_id 引用项目，但未给出项目表
-- 封面 cover_ref 取成片首帧；出片前为空，前端用色块加项目名首字占位
-- =====================================================================
CREATE TABLE IF NOT EXISTS projects (
  id                 INTEGER PRIMARY KEY AUTOINCREMENT,
  project_name       TEXT NOT NULL,
  topic              TEXT NOT NULL,                  -- 一句话选题
  genre              TEXT,                           -- 题材
  art_style          TEXT NOT NULL DEFAULT 'ANIME',  -- ANIME/REAL
  episode_count      INTEGER NOT NULL DEFAULT 1,
  episode_target_sec REAL NOT NULL DEFAULT 60,       -- 单集目标时长
  budget_per_episode INTEGER NOT NULL DEFAULT 600,   -- 单集预算上限
  cover_ref          TEXT,                           -- 封面引用，取成片首帧
  status             TEXT NOT NULL DEFAULT 'ACTIVE',
  is_deleted         INTEGER NOT NULL DEFAULT 0,
  create_time        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_projects_time ON projects(create_time);

-- =====================================================================
-- 模块一：多阶段 Agent 编排与工作流控制面（4 表）
-- =====================================================================

-- 流水线运行表：一次 wf_run = 一集一个阶段的运行
CREATE TABLE IF NOT EXISTS wf_run (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  run_no        TEXT NOT NULL,                       -- 运行编号（唯一）
  project_id    INTEGER NOT NULL,                    -- 项目ID
  stage         TEXT NOT NULL,                       -- 阶段 MARKET/STORY/BOARD/MEDIA
  status        TEXT NOT NULL DEFAULT 'PENDING',     -- 运行状态
  budget_credit INTEGER NOT NULL DEFAULT 0,           -- 本次预算积分
  spent_credit  INTEGER NOT NULL DEFAULT 0,           -- 已花积分
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_run_no ON wf_run(run_no);
CREATE INDEX IF NOT EXISTS idx_project_stage ON wf_run(project_id, stage);

-- 步骤状态表：DAG 节点，状态只能由 wf_event 推进，不准直接 update
CREATE TABLE IF NOT EXISTS wf_step (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          INTEGER NOT NULL,
  step_key        TEXT NOT NULL,                     -- 步骤键（DAG 节点）
  state           TEXT NOT NULL DEFAULT 'PENDING',   -- 7 态: PENDING/READY/RUNNING/WAITING_GATE/SUCCEEDED/FAILED/ESCALATED
  revision_no     INTEGER NOT NULL DEFAULT 0,        -- 已修订轮次，上限 2
  is_gate         INTEGER NOT NULL DEFAULT 0,        -- 是否人工门
  idempotency_key TEXT,                              -- 幂等键
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_run_step ON wf_step(run_id, step_key);
CREATE UNIQUE INDEX IF NOT EXISTS uk_idem ON wf_step(idempotency_key);

-- 事件回执表（只追加）：一个步骤多条事件，按 seq_no 回放还原任意时刻状态
CREATE TABLE IF NOT EXISTS wf_event (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id      INTEGER NOT NULL,
  step_id     INTEGER NOT NULL,
  event_type  TEXT NOT NULL,                         -- READY/DISPATCH/SUCCEED/INSUFFICIENT/RETRY/REVISION_CAP/GATE_APPROVE/GATE_REVISE
  task_id     TEXT NOT NULL,
  payload_fp  TEXT,                                  -- 结果规范 JSON 指纹 sha256
  seq_no      INTEGER NOT NULL,                      -- 事件序号（回放用）
  remark      TEXT,                                  -- 人工打回意见（复现补充，原表没有）
  create_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_task_event ON wf_event(task_id, event_type, payload_fp);
CREATE INDEX IF NOT EXISTS idx_run_seq ON wf_event(run_id, seq_no);

-- 产物版本表：下游用 ref_uri 引用上游，不复制正文
CREATE TABLE IF NOT EXISTS artifact_version (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id        INTEGER NOT NULL,
  step_id       INTEGER NOT NULL,
  artifact_type TEXT NOT NULL,
  ref_uri       TEXT NOT NULL,                       -- ref://类型/run/步骤
  version       INTEGER NOT NULL DEFAULT 1,
  content_fp    TEXT NOT NULL,                       -- 内容指纹
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_ref_ver ON artifact_version(ref_uri, version);
CREATE INDEX IF NOT EXISTS idx_run_step ON artifact_version(run_id, step_id);

-- =====================================================================
-- 模块二：剧本 -> 可生成分镜规格引擎（4 表）
-- =====================================================================

-- 分镜稿表：一集分镜稿
CREATE TABLE IF NOT EXISTS storyboard (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id      INTEGER NOT NULL,
  episode_no  INTEGER NOT NULL,
  target_sec  REAL NOT NULL,                         -- 目标总时长（秒）
  shot_count  INTEGER NOT NULL DEFAULT 0,             -- 镜头数 12~20
  revision_no INTEGER NOT NULL DEFAULT 0,
  status      TEXT NOT NULL DEFAULT 'DRAFT',          -- DRAFT/CHECKING/PASSED/ESCALATED
  is_deleted  INTEGER NOT NULL DEFAULT 0,
  create_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_run_ep ON storyboard(run_id, episode_no);

-- 镜头规格表：spec_json 存结构化细节，与 Pydantic 模型一一对应
CREATE TABLE IF NOT EXISTS shot_spec (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  storyboard_id INTEGER NOT NULL,
  shot_no       INTEGER NOT NULL,
  shot_size     TEXT NOT NULL,                       -- 景别（封闭枚举）
  camera        TEXT NOT NULL,                       -- 机位 CAM1~CAM4
  movement      TEXT NOT NULL,                       -- 镜头运动及动机
  duration_sec  REAL NOT NULL,                       -- 时长 4~15 秒
  spec_json     TEXT NOT NULL,                       -- 光比/运动三层/起止态/道具持有者(JSON)
  gen_unit      INTEGER NOT NULL,                    -- 生成单元编号
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_sb_shot ON shot_spec(storyboard_id, shot_no);

-- 判据定义表：138 条判据（分镜70/资产32/剧本23/分集13），每条带事故来源和改法模板
CREATE TABLE IF NOT EXISTS judge_rule (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  rule_code    TEXT NOT NULL,
  scope        TEXT NOT NULL,                        -- SHOT/ASSET/SCRIPT/EPISODE
  severity     TEXT NOT NULL DEFAULT 'BLOCK',        -- BLOCK/WARN
  incident_ref TEXT,                                 -- 对应真实事故
  fix_hint     TEXT,                                 -- 改法模板
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_rule_code ON judge_rule(rule_code);

-- 判据结果表：每次检查每条判据的结果，可挂整集或具体镜头
CREATE TABLE IF NOT EXISTS judge_result (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  storyboard_id INTEGER NOT NULL,
  shot_id       INTEGER,                             -- 镜头ID，整集级判据为空
  rule_id       INTEGER NOT NULL,
  passed        INTEGER NOT NULL,
  detail        TEXT,                                -- 失败详情与改法
  create_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_sb_pass ON judge_result(storyboard_id, passed);

-- =====================================================================
-- 模块三：跨镜一致性体系（4 表）
-- =====================================================================

-- 资产锚点表：@CHR/@SCN/@PRP 统一锚点
CREATE TABLE IF NOT EXISTS asset_anchor (
  id            INTEGER PRIMARY KEY AUTOINCREMENT,
  project_id    INTEGER NOT NULL,
  anchor_code   TEXT NOT NULL,                       -- @CHR_/@SCN_/@PRP_ 锚点
  anchor_type   TEXT NOT NULL,                       -- CHR/SCN/PRP
  identity_lock TEXT,                                -- 身份锁：标志特征+发型(JSON)
  lock_enabled  INTEGER NOT NULL DEFAULT 1,          -- 身份锁开关（A/B 用）
  spec_text     TEXT NOT NULL,                       -- 资产规格描述
  is_deleted    INTEGER NOT NULL DEFAULT 0,
  create_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_proj_anchor ON asset_anchor(project_id, anchor_code);

-- 参考图表：角色正/侧/背三视图，正面图预存 SFace 128 维特征
CREATE TABLE IF NOT EXISTS asset_ref_image (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  anchor_id        INTEGER NOT NULL,
  view             TEXT NOT NULL,                    -- FRONT/SIDE/BACK
  image_ref        TEXT NOT NULL,                    -- 图片产物引用
  face_embedding   BLOB,                             -- SFace 128 维特征
  provider_task_id TEXT,                             -- 出图任务ID
  is_deleted       INTEGER NOT NULL DEFAULT 0,
  create_time      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_anchor_view ON asset_ref_image(anchor_id, view);

-- 人物外观审查表（只追加）：出完定妆图后，逐个角色由用户确认「满意 / 不满意」。
-- 一个角色一轮审查一条记录；同一轮重复提交由唯一索引挡住。
CREATE TABLE IF NOT EXISTS asset_review (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id      INTEGER NOT NULL,
  anchor_code TEXT NOT NULL,                         -- @CHR-01
  revision_no INTEGER NOT NULL DEFAULT 0,            -- 定妆图第几轮
  decision    TEXT NOT NULL,                         -- APPROVE / REVISE
  comment     TEXT,                                  -- 不满意时的具体意见
  reviewer    TEXT NOT NULL DEFAULT 'user',
  create_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_asset_review ON asset_review(run_id, anchor_code, revision_no);
CREATE INDEX IF NOT EXISTS idx_asset_review_run ON asset_review(run_id);

-- 道具三态账本：初始位置 -> 持有者 -> 结束状态，相邻镜头前后对不上即断裂
CREATE TABLE IF NOT EXISTS prop_ledger (
  id               INTEGER PRIMARY KEY AUTOINCREMENT,
  storyboard_id    INTEGER NOT NULL,
  prop_anchor_id   INTEGER NOT NULL,
  shot_no          INTEGER NOT NULL,
  init_pos         TEXT,                             -- 初始位置
  holder_anchor_id INTEGER,                          -- 持有者锚点ID
  end_state        TEXT,                             -- 结束状态
  is_deleted       INTEGER NOT NULL DEFAULT 0,
  create_time      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_sb_prop_shot ON prop_ledger(storyboard_id, prop_anchor_id, shot_no);

-- 身份比对结果表：YuNet 检测 + SFace 余弦相似度 + VLM 结构化复核
CREATE TABLE IF NOT EXISTS identity_check (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  shot_id     INTEGER NOT NULL,
  anchor_id   INTEGER NOT NULL,
  face_found  INTEGER NOT NULL DEFAULT 0,            -- YuNet 是否检出人脸
  cos_sim     REAL,                                  -- SFace 余弦相似度
  vlm_verdict TEXT,                                  -- VLM 结构化复核结论(JSON)
  passed      INTEGER NOT NULL DEFAULT 0,
  create_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_shot_anchor ON identity_check(shot_id, anchor_id);

-- =====================================================================
-- 模块四：多模型媒体生成编排与成本治理（4 表）
-- =====================================================================

-- 预算令牌表：每个 run 一个，预占用 BEGIN IMMEDIATE + version 乐观锁
CREATE TABLE IF NOT EXISTS budget_token (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          INTEGER NOT NULL,
  limit_credit    INTEGER NOT NULL,                  -- 预算上限积分
  reserved_credit INTEGER NOT NULL DEFAULT 0,        -- 已预占积分
  actual_credit   INTEGER NOT NULL DEFAULT 0,        -- 实扣积分
  llm_tokens      INTEGER NOT NULL DEFAULT 0,        -- 文本模型累计 token（第二期记账用）
  brake_status    TEXT NOT NULL DEFAULT 'OPEN',      -- OPEN/BRAKED
  version         INTEGER NOT NULL DEFAULT 0,        -- 乐观锁版本
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_bt_run ON budget_token(run_id);

-- 生成任务账本：每个出图/出片任务一行，幂等键防重复提交
CREATE TABLE IF NOT EXISTS gen_task (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id          INTEGER NOT NULL,
  shot_no         INTEGER NOT NULL,
  channel         TEXT NOT NULL,                     -- IMAGE/VIDEO/AUDIO/EDIT
  provider        TEXT NOT NULL,                     -- seedance/gpt-image
  idempotency_key TEXT NOT NULL,
  submit_id       TEXT,                              -- 平台提交ID
  est_credit      INTEGER NOT NULL DEFAULT 0,        -- 预估积分
  actual_credit   INTEGER,                           -- 实扣积分
  status          TEXT NOT NULL DEFAULT 'PENDING',   -- PENDING/SUBMITTED/SUCCEEDED/FAILED
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_gt_idem ON gen_task(idempotency_key);
CREATE INDEX IF NOT EXISTS idx_run_shot ON gen_task(run_id, shot_no);

-- 价表：按 provider+channel 计价
CREATE TABLE IF NOT EXISTS price_table (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  provider        TEXT NOT NULL,
  channel         TEXT NOT NULL,
  unit            TEXT NOT NULL,                     -- 计价单位 张/秒/条
  credit_per_unit REAL NOT NULL,                     -- 单价积分
  effective_from  TEXT NOT NULL,                     -- 生效时间
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_prov_ch ON price_table(provider, channel, effective_from);

-- 对账记录表：预估合计 vs 实扣合计
CREATE TABLE IF NOT EXISTS reconcile_record (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id       INTEGER NOT NULL,
  est_total    INTEGER NOT NULL,
  actual_total INTEGER NOT NULL,
  diff         INTEGER NOT NULL DEFAULT 0,
  diff_detail  TEXT,                                 -- 差异明细(JSON)
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_rr_run ON reconcile_record(run_id);

-- =====================================================================
-- 模块五：AIGC 质量评测与回归体系（4 表）
-- =====================================================================

-- 评测集表：20 套，每套对应一个 Agent
CREATE TABLE IF NOT EXISTS eval_suite (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  suite_code     TEXT NOT NULL,
  agent_name     TEXT NOT NULL,
  version        INTEGER NOT NULL DEFAULT 1,
  case_count     INTEGER NOT NULL DEFAULT 0,
  error_taxonomy TEXT,                               -- 覆盖的六类错误(JSON)
  is_deleted     INTEGER NOT NULL DEFAULT 0,
  create_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_suite_ver ON eval_suite(suite_code, version);

-- 评测样本表：254 条，DEV/HOLDOUT 分层
CREATE TABLE IF NOT EXISTS eval_case (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  suite_id    INTEGER NOT NULL,
  case_code   TEXT NOT NULL,
  polarity    TEXT NOT NULL,                         -- POS 正样本/NEG 负样本
  split       TEXT NOT NULL DEFAULT 'DEV',           -- DEV/HOLDOUT
  input_json  TEXT NOT NULL,
  expect_json TEXT NOT NULL,                         -- 期望（拒绝/拦截/产出）
  is_deleted  INTEGER NOT NULL DEFAULT 0,
  create_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_suite_case ON eval_case(suite_id, case_code);
CREATE INDEX IF NOT EXISTS idx_suite_split ON eval_case(suite_id, split);

-- 评测运行表：每次评测一行，记提示词装配指纹和模型
CREATE TABLE IF NOT EXISTS eval_run (
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  suite_id        INTEGER NOT NULL,
  split           TEXT NOT NULL,
  prompt_fp       TEXT NOT NULL,                     -- 提示词装配指纹
  model           TEXT NOT NULL,
  pass_rate       REAL,                              -- 通过率
  baseline_run_id INTEGER,                           -- 对比基线
  is_deleted      INTEGER NOT NULL DEFAULT 0,
  create_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time     TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_suite_time ON eval_run(suite_id, create_time);

-- 评测结果表：每条样本一行，机判结论+LLM判分+原始回答
CREATE TABLE IF NOT EXISTS eval_result (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  eval_run_id  INTEGER NOT NULL,
  case_id      INTEGER NOT NULL,
  mech_verdict TEXT NOT NULL,                        -- PASS/FAIL/NA
  judge_score  REAL,                                 -- LLM 判分
  raw_output   TEXT NOT NULL,                        -- 原始回答
  passed       INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_run_case ON eval_result(eval_run_id, case_id);

-- =====================================================================
-- 模块六：领域知识注入与 Prompt 装配（4 表）
-- =====================================================================

-- 规则块表：对应 skills/L1 下的 md 规则块，表里只存索引和指纹
CREATE TABLE IF NOT EXISTS skill_block (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  block_code  TEXT NOT NULL,
  level       TEXT NOT NULL DEFAULT 'L1',            -- L1 规则块/L2 深度分册
  domain      TEXT NOT NULL,                         -- 分镜/写作/评审/资产/声音/节拍/转场
  priority    INTEGER NOT NULL DEFAULT 100,          -- 裁剪优先级，越小越重要
  char_len    INTEGER NOT NULL DEFAULT 0,
  file_path   TEXT NOT NULL,                         -- md 文件路径
  content_fp  TEXT NOT NULL,                         -- 内容指纹
  is_deleted  INTEGER NOT NULL DEFAULT 0,
  create_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_block_code ON skill_block(block_code);

-- 规则块元数据表：来源/许可/适用边界/失效条件，与规则块 1:1
CREATE TABLE IF NOT EXISTS skill_block_meta (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  block_id     INTEGER NOT NULL,
  source       TEXT NOT NULL,
  license      TEXT NOT NULL,
  applies_to   TEXT NOT NULL,
  invalid_when TEXT,                                 -- 失效条件
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_block ON skill_block_meta(block_id);

-- 任务类型绑定表：某 task_type 要带哪些块、哪些必带、预算多少
CREATE TABLE IF NOT EXISTS task_type_binding (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  task_type    TEXT NOT NULL,
  block_id     INTEGER NOT NULL,
  required     INTEGER NOT NULL DEFAULT 0,           -- 是否必带
  budget_chars INTEGER NOT NULL,                     -- 该任务装配预算
  is_deleted   INTEGER NOT NULL DEFAULT 0,
  create_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  update_time  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uk_type_block ON task_type_binding(task_type, block_id);

-- 装配审计表：每次任务实际装入了哪些块、裁掉了哪些、最终 system prompt 指纹
CREATE TABLE IF NOT EXISTS assembly_log (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id     TEXT NOT NULL,
  task_type   TEXT NOT NULL,
  included    TEXT NOT NULL,                         -- 装入的块及指纹(JSON)
  trimmed     TEXT,                                  -- 被裁剪的块(JSON)
  total_chars INTEGER NOT NULL,
  prompt_fp   TEXT NOT NULL,                         -- 最终 system 指纹
  create_time TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_task ON assembly_log(task_id);

-- =====================================================================
-- update_time 触发器（模拟 MySQL ON UPDATE CURRENT_TIMESTAMP）
-- =====================================================================
CREATE TRIGGER IF NOT EXISTS trg_wf_run_ut AFTER UPDATE ON wf_run BEGIN
  UPDATE wf_run SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_wf_step_ut AFTER UPDATE ON wf_step BEGIN
  UPDATE wf_step SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_artifact_version_ut AFTER UPDATE ON artifact_version BEGIN
  UPDATE artifact_version SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_storyboard_ut AFTER UPDATE ON storyboard BEGIN
  UPDATE storyboard SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_shot_spec_ut AFTER UPDATE ON shot_spec BEGIN
  UPDATE shot_spec SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_judge_rule_ut AFTER UPDATE ON judge_rule BEGIN
  UPDATE judge_rule SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_asset_anchor_ut AFTER UPDATE ON asset_anchor BEGIN
  UPDATE asset_anchor SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_asset_ref_image_ut AFTER UPDATE ON asset_ref_image BEGIN
  UPDATE asset_ref_image SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_prop_ledger_ut AFTER UPDATE ON prop_ledger BEGIN
  UPDATE prop_ledger SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_budget_token_ut AFTER UPDATE ON budget_token BEGIN
  UPDATE budget_token SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_gen_task_ut AFTER UPDATE ON gen_task BEGIN
  UPDATE gen_task SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_price_table_ut AFTER UPDATE ON price_table BEGIN
  UPDATE price_table SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_reconcile_record_ut AFTER UPDATE ON reconcile_record BEGIN
  UPDATE reconcile_record SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_eval_suite_ut AFTER UPDATE ON eval_suite BEGIN
  UPDATE eval_suite SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_eval_case_ut AFTER UPDATE ON eval_case BEGIN
  UPDATE eval_case SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_eval_run_ut AFTER UPDATE ON eval_run BEGIN
  UPDATE eval_run SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_skill_block_ut AFTER UPDATE ON skill_block BEGIN
  UPDATE skill_block SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_skill_block_meta_ut AFTER UPDATE ON skill_block_meta BEGIN
  UPDATE skill_block_meta SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS trg_task_type_binding_ut AFTER UPDATE ON task_type_binding BEGIN
  UPDATE task_type_binding SET update_time = CURRENT_TIMESTAMP WHERE id = NEW.id;
END;

-- =====================================================================
-- 种子数据：价表（Mock 单价，第二期接真平台后按真实价表覆盖）
-- 控制面每次启动都会跑本脚本，所以这里必须幂等：同 provider+channel+unit 只插一次。
-- =====================================================================
INSERT INTO price_table(provider, channel, unit, credit_per_unit, effective_from)
SELECT provider, channel, unit, credit, eff FROM (
  SELECT 'gpt-image'  AS provider, 'IMAGE' AS channel, '张' AS unit, 12.0 AS credit, '2026-01-01 00:00:00' AS eff
  UNION ALL SELECT 'seedance',   'VIDEO', '秒', 3.0,  '2026-01-01 00:00:00'
  UNION ALL SELECT 'mock-image', 'IMAGE', '张', 0.0,  '2026-01-01 00:00:00'
  UNION ALL SELECT 'mock-video', 'VIDEO', '秒', 0.0,  '2026-01-01 00:00:00'
) AS seed
WHERE NOT EXISTS (
  SELECT 1 FROM price_table p
  WHERE p.provider = seed.provider AND p.channel = seed.channel AND p.unit = seed.unit
);

-- =====================================================================
-- 种子数据：示例项目（id=1，与历史 wf_run.project_id 对应）
-- 项目库页第一次打开时不该是空的，给一条可点的演示项目。
-- =====================================================================
INSERT OR IGNORE INTO projects(id, project_name, topic, genre, art_style, episode_count, budget_per_episode)
VALUES (1, '深夜便利店', '都市奇幻 · 凌晨三点收到一条会应验的预言短信', '都市奇幻', 'ANIME', 12, 600);


-- =====================================================================
-- 种子数据：判据清单（17 条）
-- 真源是 backend/python/agent_runtime/judges/rules.py 的 RULE_META，
-- 改判据要改代码再重新生成本段，不要直接改库——库只是给管理端页面读的投影。
-- 幂等：同 rule_code 只插一次。目标口径 138 条，其余在 P2-5 补齐。
-- =====================================================================
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'asset.anchor_required', 'ASSET', 'BLOCK', NULL, '给每个角色补 @CHR-xx 锚点，下游出图靠它定位'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'asset.anchor_required');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'asset.anchor_unique', 'ASSET', 'BLOCK', NULL, '锚点重复会让出图串脸，重新编号'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'asset.anchor_unique');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'asset.locked_visible', 'ASSET', 'WARN', '字面匹配两版都被同义改写打死（左眉旧疤 / 驼背对背驼得厉害）', '把 locked 的特征原样写进 look，别只锁不写'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'asset.locked_visible');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'market.comparable_gap', 'MARKET', 'WARN', NULL, '每个对标都要写清它没做到、我们能补的缺口'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'market.comparable_gap');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'market.comparables', 'MARKET', 'BLOCK', NULL, '至少给两个对标；只有一个说明还没摸清赛道'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'market.comparables');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'market.selling_proof', 'MARKET', 'WARN', NULL, '卖点后面补证据：剧里的具体设计，或可查的外部依据'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'market.selling_proof');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'media.budget_ceiling', 'MEDIA', 'BLOCK', NULL, '预估超预算就调低规格或调高预算，不能带病出片'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'media.budget_ceiling');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'script.beat_action', 'SCRIPT', 'BLOCK', NULL, '每个节拍都要有能被拍出来的物理动作'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'script.beat_action');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'script.dialogue_short', 'SCRIPT', 'WARN', NULL, '竖屏一屏只放十几个字，长台词拆成两句或改成动作'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'script.dialogue_short');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'shot.camera_motivation', 'SHOT', 'BLOCK', NULL, '补一句「为什么这个镜头要动」，或者直接改回固定'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'shot.camera_motivation');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'shot.camera_ratio', 'SHOT', 'WARN', '接真模型后首轮，25 镜里 16 镜都在推拉摇移', '运动镜头压到三分之一以内，优先保留有明确动机的那几个'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'shot.camera_ratio');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'shot.duration_range', 'SHOT', 'BLOCK', NULL, '把单镜调到 3–15 秒；装不下就拆成两镜，别硬拉时长'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'shot.duration_range');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'shot.one_action', 'SHOT', 'BLOCK', '第一期按逗号切分动作，25 镜里误伤 10 镜', '分号/句号切开后的后半句删掉或拆到下一镜；逗号连的修饰保留'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'shot.one_action');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'shot.size_variety', 'SHOT', 'WARN', NULL, '插入一个不同景别，景别变化是竖屏唯一的剪辑节奏'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'shot.size_variety');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'story.act_turning', 'EPISODE', 'BLOCK', NULL, '每一幕都要有转折点，且要让主角失去点什么'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'story.act_turning');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'story.episode_turn', 'EPISODE', 'BLOCK', NULL, '每集补一个具体转折事件，不要写「情绪升温」'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'story.episode_turn');
INSERT INTO judge_rule(rule_code, scope, severity, incident_ref, fix_hint)
SELECT 'story.protagonist_flaw', 'EPISODE', 'WARN', NULL, '给主角一个会害到自己的缺陷，没有缺陷的剧情只能靠巧合推进'
WHERE NOT EXISTS (SELECT 1 FROM judge_rule WHERE rule_code = 'story.protagonist_flaw');
