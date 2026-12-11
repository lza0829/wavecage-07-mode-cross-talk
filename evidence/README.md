# 弦笼 07-mode-cross-talk 验收证据档案

本档案记录「二阶正弦 → 一阶正弦安全弦」切换场景（mode cross-talk）的完整验收实测。
所有记录均由真实运行的系统产生：C++ 求解器（普通/净化双编译）+ FastAPI 后端 + React 前端（真实无头浏览器驱动）。

## 环境与服务

- 求解器：`cpp/` 下 CMake 工程，本地以 g++-12 分别构建 `build-normal`（普通）与 `build-asan`（`-fsanitize=address` 净化）两份二进制。
- 后端：`backend/`，uvicorn 运行于 `127.0.0.1:13040`，门限取默认（求解耗时上限 15000ms、安检耗时上限 30000ms）。
- 前端：`frontend/`，vite dev 运行于 `127.0.0.1:8040`，`/api` 代理至后端。
- 取证脚本留档于 `tools/`：`protocol.py`（API 侧协议）、`fe_verify.mjs`（前端侧协议，puppeteer 驱动真实 Chrome）。

## 复现方式

1. 后端：`/tmp/run_backend.sh`（内部以默认门限起 `uvicorn app.main:app --port 13040`，工作目录 `backend/`）。
2. 前端：`cd frontend && npm run dev`（端口 8040）。
3. API 侧协议：`python3 tools/protocol.py`（约 15–25 分钟，逐段写摘要并核验班次）。
4. 前端侧协议：`node tools/fe_verify.mjs`（需 puppeteer 与可用的 chrome-headless-shell，约 2–8 分钟）。

## 目录索引

| 路径 | 内容 |
| --- | --- |
| `protocol_log.jsonl` | API 侧每一次调用的流水（时间、请求、响应摘要、接口耗时） |
| `protocol_run.log` | API 协议逐项判定输出（88 项 PASS，0 FAIL） |
| `verdicts.json` | API 协议全部判定汇总（含甲线/乙线、计数起止） |
| `segments/` | 「二阶、一阶、二阶、一阶」各段及穿插段的完整响应留档 |
| `summaries_archive/` | 连续摘要档案：每段求解后随即写出的弦况摘要（01–09，时间连续） |
| `drills/` | 稳定比收口、对照合取、能量漂移门、安检净跑四项演练独立记录（另附旁侧「烫手稳定比」演练记录） |
| `interleave/` | 邻册细网格抽测、净化安检净态等穿插核验留档 |
| `frontend/` | 前端核验：红态/绿态记录、截图、前端读数与接口当轮相等判定 |
| `REPORT.md` | 验收结论报告 |

## 关键结论（详见 REPORT.md）

1. **红态**（`frontend/red_record.json`）：只改选弦册标题而不重新推进求解时，闸列对照读数（0.000419，二阶量级）与弦床峰数（双峰）仍残留二阶特征，底栏摘要亦仍为二阶——单凭改标题字样不算切换。
2. **绿态**（`frontend/green_record.json`）：重新推进求解后，弦册标题、弦床峰形（单峰）、闸列指标（0.000473，一阶门内）、弦况摘要、演练结果五处同轮对齐为一阶；一阶与二阶各自独立过关且互不污染。红态记录时间早于绿态记录时间，早晚分明。
3. API 侧「二阶、一阶、二阶、一阶」交替实测：切回一阶后对照误差严格收敛于一阶许可上限（≤3e-3，实测 0.000472569），波峰呈一阶单峰形态，稳定比与能量漂移同时达标，净化安检净态，单次耗时合规。
4. 收尾时求解、安检、演练三项计数均实现增长（0,0,0 → 17,3,7，前端核验后进一步增长），进程异常保持为零。
