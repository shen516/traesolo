# AGENTS.md — TraeSolo 足球量化分析

面向 AI 编码助手（Trae / Cursor / Claude Code 等）的项目级配置。会话开始时会自动读取本文件。

## 项目一句话

足球纯竞技量化分析工具 5.0（FastAPI + Vue3 全栈）。**仅供学习、研究与数据分析**：任何文案与 UI 不得构成投注建议、禁止赌博引导。

## 常用命令（Windows / PowerShell）

| 操作 | 命令 |
|------|------|
| 一键启动前后端 | 根目录 `start.bat` |
| 后端启动 | `cd backend` → `.\.venv\Scripts\python.exe main.py` → http://localhost:8000（API 前缀 `/api/v1`，文档 `/docs`） |
| 前端启动 | `cd frontend` → `npm run dev` → http://localhost:5173 |
| 后端全量测试 | `cd backend` → `.\.venv\Scripts\python.exe -m pytest tests -q -p no:warnings`（输出中文乱码时先执行 `$env:PYTHONUTF8=1`） |
| 单个测试 | 同上 + `tests/test_xxx.py::test_name` |
| 前端 lint | `cd frontend` → `npm run lint`（`lint:fix` 自动修复；日常上限 `--max-warnings 50`；CI 用 `lint:ci` 要求 0 warning） |
| 前端单测 | `cd frontend` → `npm run test:unit`（Vitest，纯逻辑模块） |
| 前端构建 | `cd frontend` → `npm run build` |
| Docker 部署（全容器） | 根目录 `docker compose up -d --build`（API 8000 / 前端 80 / redis / mysql / rq-worker） |
| 线上 host 模式 | `docker compose -f docker-compose.host.yml --env-file .env up -d --build`；后续更新见 `DOC/阿里云Linux部署环境与命令.md` §3.5.3 |

> 注意：`DOC/` 历史文档中出现的 `pytest -X utf8` 参数在当前环境已失效（报 unrecognized arguments），勿再使用。

## 架构速览（跨文件才能理解的要点）

- **入口** `backend/main.py`：启动时建表（`create_all` + `ensure_schema` + `init_database` 种子）、挂鉴权中间件（除白名单外所有请求需登录）、按 `register_all` → `cleanup_orphan_tasks` → `restore_from_db` → `scheduler.start()` 顺序启动调度；`/metrics` 暴露 Prometheus。
- **请求流**：`frontend/src/api/*` → `backend/api/*`（19 个业务模块 + health，统一在 `api/__init__.py` 注册，前缀 `/api/v1`）→ `services/*` → `db/models.py`。
- **配置单一来源** `backend/config.yaml`：模型参数、风控阈值、采集 SLA、Redis、数据库连接；生产可用环境变量 `DATABASE_URL` 覆盖（勿提交真实密码）。
- **预测链路**：`services/ensemble_registry.py`（融合权重存 DB、可动态加载）→ `prediction_runner.py` → `prediction_cache.py`；五路融合：ELO + 泊松 + xG + 蒙特卡洛 + 市场赔率（`config.yaml` `ensemble.market_odds` 控制开关与权重上限，无赔率场按其余四路重归一）。泊松含 Dixon-Coles 低分修正（ρ 为第四超参，`poisson.rho` / `hyperparams.poisson_rho_options`，分联赛搜索）。
- **模型训练**：`scripts/run_full_train.py` 触发；分联赛网格搜索 + 指数平滑（`config.yaml` 的 `ensemble` 段），权重写回 DB。改模型参数优先改 `config.yaml` 与 `models/`、`services/ensemble_registry.py`。
- **数据采集**：`services/crawler_service.py` 统一调度，P1/P2/P3 优先级 + 分联赛 SLA + quality_alerts；具体爬虫散落在 `services/*_crawler.py`。改采集域先读 `.cursor/skills/traesolo-data-crawler/SKILL.md`。**第二统计源（P2）**：500 fenxi `stat-{fid}.shtml` 页写 `match_team_stats`（`source` 区分 ESPN/500 双源行，唯一约束 `(match_id, team_id, source)`）；历史回补 `scripts/backfill_500_team_stats.py`（幂等断点续跑、`--cross-validate N` 双源采样）；质量看板 `cross_source` 双源射门一致率；xG 训练 ESPN 球员行优先、500 行兜底。
- **模型隐含赔率**：`services/model_odds_service.py` 由融合概率换算公平赔率（1/p，去水）落 `match_model_odds` 表（每场一行）；预测落库时自动写入，历史回补 `scripts/backfill_model_odds.py`（幂等断点续跑、`--all` 强制覆盖）；赛事详情 API 挂 `model_odds` 字段。仅供研究对照，不构成投注建议。
- **调度 / 队列（三层架构，详见 `DOC/设计/定时任务调度架构.md`）**：
  - 层1 `services/task_registry.py`：任务定义单一数据源（36 任务 = 26 采集 + 10 系统，6-tuple `(task_id, func, interval, name, category, description)`）；**新增任务只改这里**。`RETIRED_TASK_IDS`（下线任务，`cleanup_orphan_tasks` 会清库记录）、`DEFAULT_ENABLED_TASK_IDS`（首次注册默认启用）。
  - 层2 `services/scheduler.py`：`scheduler` 单例，纯调度引擎（schedule 库，1s 轮询）；到点回调只 `dispatch_task` 入队、不执行任务体；`is_enabled` 以 `scheduled_task_status` 表为准；任务必须 `.tag(task_id)` 才能被 `schedule.clear(task_id)` 清理。
  - 层3 `services/task_dispatcher.py`：入队编排（`dispatch_task` 四态 `queued/busy/missing/error`）；`invoke_scheduled_task` 做锁交接 → phase=running → 心跳 → 执行 → finally 释放，防双跑。
  - 执行通道 `services/job_queue.py`：RQ 队列（train/crawl）优先，Redis 不可用回退守护线程；超时 `default_timeout`=7200s、`queue_wait_timeout`=1200s（排队未接手即判 failed 释放锁）。
  - `backend/worker.py`：`register_all(enable_defaults=False)` 只注册不写库，消费队列（`work(with_scheduler=False)`）。`RUN_SCHEDULER=0` 的 API-only 进程跳过调度。
  - Redis 锁（`train_lock` / `task_run_lock`）不可用时自动回退内存实现。
- **权限体系**：`api/authz.py` 权限码（如 `simulation:view`）+ `init_db.py` 种子（roles/permissions 表）。**新增权限必须同时改 authz 与种子**。
- **前端约定**：图表逻辑在 `composables/`（useMatchCharts 等）；状态在 `stores/user.js`、`follows.js`；`router/index.js` 有登录/权限守卫；图表统一 ECharts（`utils/echarts`、`utils/chartTheme`）。
- **DB 变更流程**：`db/models.py` 加模型 → Alembic 生成迁移；不要手工改表。

## 关键约束（不可违反）

1. **产品边界**：仅供学习/研究/数据分析，任何文案与 UI 不得构成投注建议、禁止赌博引导。
2. **权威来源**：以仓库代码与 `DOC/`、`backend/模型训练数据梳理.md` 为准；`requirements.md` 含未落地需求，勿按它硬改已实现架构。
3. **模拟预测只读**：`simulation_service.py` / `simulate` 接口不得写入 `predictions` 表（只落 `simulation_history`）。
4. **Windows + OpenBLAS**：大规模蒙特卡洛模拟（≥50k）需 `OPENBLAS_NUM_THREADS=1`，否则可能报 "OpenBLAS: memory allocation" 崩溃。
5. **Python ≥ 3.12**（requirements.txt 与 Dockerfile 一致）；**Pydantic V2**，禁用已弃用 API（`tests/test_pydantic_v2.py` 有守卫）。
6. **测试基线**：当前 `671 passed, 0 skipped`（2026-12-12 实测，含权限矩阵 8 项 + 三类赔率集成 6 项 + P2 可观测性 9 项 + 伤停加权 2 项 + 推送服务 74 项 + walk-forward 验证前视修复 5 项 + 市场赔率融合 12 项 + Dixon-Coles 低分修正 11 项 + 赔率回补 9 项 + RPS 指标 7 项 + P2 第二统计源 12 项 + P3 环境特征入训练 5 项 + P3 滚动折数记账 2 项 + Understat 哨兵 6 项 + 数据场景影子模式 21 项 + 场景生效 S1/S5 5 项 + 场景选优闭环 Phase C 17 项 + 场景质量看板与降级告警 Phase D 12 项 + 模型隐含赔率落库 8 项；竞彩交易时间依赖 `test_derive_sale_status_closed` 依赖运行时段，个别时段会 flaky）。改后端必须跑全量测试；新增功能配测试（`tests/conftest.py` 提供 `client` / `admin_token` fixture；注意 `db.models.Base` 与 `db.database.Base` 是两个 metadata，离线直连 DB 的测试需用前者自建表）。
7. **前端 lint**：日常 `--max-warnings 50`，CI `lint:ci` 为 0；改动文件需过 eslint。

## 权威文档（改对应域前先读）

- 表结构：`DOC/数据库表设计.md`、`DOC/database_schema.sql`
- 代码风格：`DOC/代码规范.md`
- 算法与场景：`DOC/竞彩赔率分析算法.md`、`DOC/预测分析场景规则.md`
- 定时任务调度：`DOC/设计/定时任务调度架构.md`（三层架构、35 任务清单、启动/恢复/到点链路、锁与心跳、扩展指南）
- 部署：`DOC/部署与工作流文档.md`、`DOC/阿里云Linux部署环境与命令.md`
- **优化与后续规划（改动前必读）**：`DOC/2026-11-13 未完成事项整合清单.md`（待办唯一入口）、`DOC/2026-11-13 开发计划.md`（M0~M5 阶段与验收门禁）；历史规划文档归档于 `DOC/归档/`
- 领域 Skill：`.cursor/skills/traesolo-football-quant`（通用）、`traesolo-model-training`（训练/融合）、`traesolo-data-crawler`（采集/调度）
