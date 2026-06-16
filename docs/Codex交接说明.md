# Codex 项目交接说明

本文档用于新 Codex 账号快速接手本项目。先读本文件，再读 `README.md` 和 `docs/趋势票BS点策略理论说明.md`。

## 1. 项目当前定位

本项目是 A 股趋势票 B/S 点辅助分析系统，当前重点不是全市场自动交易，而是：

1. 单股 B/S 点复盘；
2. 自选池批量分析；
3. 市场热度生成观察池；
4. 收盘后生成次日观察计划；
5. 盘中由用户按确认条件人工决策。

系统不是自动交易系统，也不是看到 B 点就无脑买入。所有 B 点都应理解为“次日观察信号”。

## 2. 必读文件

| 文件 | 作用 |
| --- | --- |
| `AGENTS.md` | 项目开发规则，尤其是不允许未来函数、改完要跑测试、策略变化要同步理论文档。 |
| `README.md` | 运行方式、输出文件、日常使用流程。 |
| `docs/趋势票BS点策略理论说明.md` | 策略理论、B/S 点定义、版本记录。改策略逻辑时必须同步更新。 |
| `src/signals.py` | B0/B1/B2/B2增强/B3 和 S1/S2/S3 信号核心逻辑。 |
| `src/single_stock.py` | 单股分析、当前状态、历史信号、BS 点图。 |
| `src/market_heat.py` | 市场热度、自选池、主线可信度和一日游风险评分。 |
| `src/watchlist.py` | 自选池批量分析。 |

## 3. 当前策略版本

当前文档记录到 V2.3。

核心变化：

1. B0：主升启动放量突破，只作为观察信号；
2. B1：回踩10日线不破，不自动买入，次日确认；
3. B2：平台突破必须使用前20日高点，不包含当天；
4. B2增强：VCP缩量突破，优先级高于普通 B2；
5. B3：分歧后放量反包，优先观察；
6. 市场热度层从“每日热股”升级为“市场情绪 → 主线板块 → 趋势核心 → B/S 点复核”。

## 4. 日常运行命令

进入项目：

```powershell
cd D:\project\py\trend_backtest
```

生成市场热度和今日自选池：

```powershell
python run_market_heat.py --board_type both --top_boards 10 --top_stocks_per_board 10 --max_watchlist_size 80 --min_amount 500000000 --eastmoney_page_size 20 --request_delay 2
```

如果需要代理，先设置环境变量：

```powershell
$env:MARKET_HEAT_PROXY_API_URL="用户自己的代理提取接口URL"
python run_market_heat.py --board_type both --top_boards 10 --top_stocks_per_board 10 --max_watchlist_size 80 --min_amount 500000000 --eastmoney_page_size 20 --request_delay 3
```

批量分析今日自选池：

```powershell
python run_watchlist.py --watchlist outputs\市场热度\今日自选池.xlsx --data_dir data\raw --start 2024-01-01 --end 2026-06-30 --limit 80 --output_dir outputs\自选池分析
```

单股分析：

```powershell
python run_single_stock.py --code 600246 --name 万通发展 --start 2024-01-01 --end 2026-06-30
```

指定日期信号诊断：

```powershell
python run_single_stock.py --code 600246 --name 万通发展 --start 2024-01-01 --end 2026-06-30 --debug-date 2026-04-27
```

## 5. 每天重点看哪些文件

市场热度：

1. `outputs/市场热度/市场情绪温度计.xlsx`
2. `outputs/市场热度/今日板块热度.xlsx`
3. `outputs/市场热度/今日自选池.xlsx`
4. `outputs/市场热度/市场热度错误日志.xlsx`

自选池分析：

1. `outputs/自选池分析/自选池汇总.xlsx`
2. `outputs/自选池分析/今日B点候选.xlsx`
3. `outputs/自选池分析/今日S点预警.xlsx`

单股分析：

1. `outputs/单股分析/<股票名>/<股票名>_当前状态.xlsx`
2. `outputs/单股分析/<股票名>/<股票名>_历史信号明细.xlsx`
3. `outputs/单股分析/<股票名>/<股票名>_BS点图.png`

## 6. 已知坑位

1. `PermissionError` 通常是 WPS/Excel 打开了输出文件，关闭表格后重跑。
2. 如果 `今日板块热度.xlsx` 只有“东方财富股票人气榜”一行，说明板块接口失败，只走了人气榜兜底；这时 `主线可信度分` 和 `综合观察分` 为 0 是正常的，不能当作真实趋势核心池。
3. 代理不稳定时会出现 `ProxyError`、`407 Proxy Authentication Required`、`RemoteDisconnected`、`Read timed out`。
4. 代理提取 URL 不要写死进代码，也不要提交到文档。
5. 回测核心必须继续使用本地 CSV；联网只允许在用户显式运行市场热度、单股下载或自选池下载时发生。
6. 任何策略逻辑、B/S 点定义、参数默认值、输出含义变化，都必须同步更新 `docs/趋势票BS点策略理论说明.md`。

## 7. 测试要求

每次修改后运行：

```powershell
python -m pytest tests
```

最近一次已知通过状态：

```text
34 passed
```

如果测试失败，先修测试，再继续新增功能。

## 8. 给新 Codex 的第一条提示词

可以把下面这段直接发给新 Codex：

```text
你现在接手 D:\project\py\trend_backtest 项目。这是 A 股趋势票 B/S 点辅助分析系统，请先阅读 AGENTS.md、README.md、docs/Codex交接说明.md 和 docs/趋势票BS点策略理论说明.md。

接手要求：
1. 不要从零重写项目；
2. 不要大改核心策略，先理解现有 B0/B1/B2/B2增强/B3 和 S1/S2/S3；
3. 不允许引入未来函数；
4. 回测核心只读本地 CSV；
5. 市场热度/自选池辅助脚本可以在用户明确运行时调用 AkShare；
6. 所有用户输出继续使用中文文件名、中文列名、xlsx/csv；
7. 每次改策略、信号、参数或输出含义，都要同步更新 docs/趋势票BS点策略理论说明.md；
8. 修改后必须运行 python -m pytest tests。

当前用户最关心的是：减少每日人工选股工作量，但不要把每日热股误当趋势核心。请重点维护 run_market_heat.py、src/market_heat.py、run_watchlist.py、src/watchlist.py、run_single_stock.py 和 src/signals.py。

请先做一次项目熟悉：说明当前系统如何每天运行、最新输出看哪些文件、市场热度失败时如何判断是否只走了人气榜兜底，然后等待我给你具体任务。
```

