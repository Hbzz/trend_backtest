# A 股趋势票 B/S 点回测系统

这是一个基于本地 CSV 日线行情的轻量级 A 股趋势交易回测系统。系统不联网，不调用外部行情 API，所有当日收盘确认的 B/S 信号都在下一交易日开盘执行，避免未来函数。

## 目录结构

```text
trend_backtest/
  data/
    raw/          # 放真实行情 CSV，每个股票一个文件
    sample/       # 示例 CSV
  outputs/
    reports/      # 中文 CSV/XLSX/JSON 报告
    charts/       # 中文图表
  src/
  tests/
  run_backtest.py
```

## CSV 字段

每个股票一个 CSV，至少包含：

```text
trade_date,code,name,open,high,low,close,pre_close,volume,amount
```

可选字段：

```text
adj_factor,is_st,is_suspended,limit_up,limit_down
```

`amount` 默认按元处理。`is_st` 和 `is_suspended` 存在时会过滤；没有 `limit_up` 和 `limit_down` 时不限制涨跌停成交，但组合模块已预留接口。

## 策略规则

趋势过滤：

```text
close > ma20
ma5 > ma10 > ma20
ma20 > ma20.shift(5)
ret_60 > 20%
amount_ma20 > min_amount_ma20
```

B 点：

```text
B0：主升启动放量突破
B1：回踩 10 日线不破后企稳
B2：平台放量突破前 20 日高点（使用前20日高点，不包含当天）
B3：分歧后放量反包
```

S 点：

```text
S1：有效跌破 10 日线，按 --sell_mode half/full 减仓或清仓
S2：跌破 20 日线，清仓
S3：盈利超过 15% 后高位放量长上影，卖出 50%
```

## 运行

安装依赖：

```bash
pip install -r requirements.txt
```

把真实 A 股日线 CSV 放入 `data/raw/`，然后运行：

```bash
python run_backtest.py --data_dir data/raw --start 2024-01-01 --end 2026-06-30
```

## 单股票测试版本

当前推荐先使用单股票入口，不需要扫描全市场：

```bash
python run_single_stock.py --code 002384 --name 东山精密 --start 2020-01-01 --end 2026-06-30
```

也可以只传股票代码：

```bash
python run_single_stock.py --code 002384 --start 2020-01-01 --end 2026-06-30
```

如需复盘某个重点日期的 B 点条件，可以加 `--debug-date`：

```bash
python run_single_stock.py --code 600246 --name 万通发展 --start 2026-01-01 --end 2026-06-30 --debug-date 2026-04-27
```

程序会优先读取本地单只股票数据：

```text
data/raw/东山精密.csv
data/raw/002384.csv
```

如果只传 `code`，但本地文件名是股票名称，程序会根据 CSV 内的股票代码识别。若本地没有数据，会使用 AkShare 下载这一只股票的日线数据，并保存为 `data/raw/股票名称.csv` 或 `data/raw/股票代码.csv`。

单股输出目录：

```text
outputs/单股分析/东山精密/
```

核心输出：

| 文件 | 说明 |
| --- | --- |
| 东山精密_策略总览.xlsx | 查看单股整体收益、回撤、胜率、盈利因子、最好/最差 B 点。 |
| 东山精密_交易明细.xlsx | 查看每一笔 B 点买入、S 点卖出或回测结束清仓记录。 |
| 东山精密_B点统计.xlsx | 比较 B0、B1、B2、B2增强、B3 的胜率、平均收益和盈利因子。 |
| 东山精密_当前状态.xlsx | 查看最新交易日趋势状态、当前 B/S 点、观察条件和失效条件。 |
| 东山精密_历史信号明细.xlsx | 查看历史每天是否出现 B/S 点、诊断字段和未触发原因。 |
| 东山精密_指定日期信号诊断.xlsx | 使用 `--debug-date` 时生成，查看指定日期 B0/B1/B2/B3 条件是否满足。 |
| 东山精密_BS点图.png | 查看收盘价、5/10/20 日均线和 B/S 点标记。 |

## V2.1 信号说明

V2.1 对 B 点做了更细的分层：

| 信号 | V2.1 定位 | 说明 |
| --- | --- | --- |
| B0：主升启动放量突破 | 主升启动观察信号 | 放量突破前20日高点，成交额或成交量明显放大，收盘位置较强，只观察，不直接自动买入。 |
| B1：回踩10日线不破 | 优先观察信号 | 收盘出现后不直接回测买入，次日需要盘中确认不破10日线、不破信号日低点，并人工确认是否站上分时均价线。 |
| B2：平台放量突破 | 激进信号 | 普通突破默认不作为主推荐，容易追高，次日优先等回踩平台上沿确认。 |
| B2增强：VCP缩量突破 | 主推荐信号 | 最近20日内至少两次回调，回调幅度缩小、成交量收缩，当日再放量突破前20日高点。 |
| B3：分歧后放量反包 | 优先观察信号 | 次日观察反包阳线是否守住、板块是否同步修复。 |

`今日B点候选.xlsx`、`当前状态.xlsx`、`历史信号明细.xlsx` 会输出信号优先级、适合仓位、是否容易追高、失效条件、未触发 B 点原因，以及次日盘中确认计划。

## 市场热度与自选池自动化

当前系统新增一个可选自动化层，用于减少每天手工选股。注意：回测核心仍然只读取本地 CSV；市场热度脚本只有在你显式运行时，才会通过 AkShare 获取公开板块和成份股数据。

第一步，生成市场热度和今日自选池：

```bash
python run_market_heat.py --board_type both --top_boards 10 --top_stocks_per_board 10 --max_watchlist_size 80 --min_amount 500000000
```

如果你的网络访问东方财富接口不稳定，建议用代理提取接口。PowerShell 中先设置环境变量，再运行脚本：

```powershell
$env:MARKET_HEAT_PROXY_API_URL="你的代理提取接口URL"
python run_market_heat.py --board_type both --top_boards 10 --top_stocks_per_board 10 --max_watchlist_size 80 --min_amount 500000000 --request_delay 1.5
```

也可以直接传参数，但 URL 里有 `&` 时一定要加引号：

```powershell
python run_market_heat.py --proxy_api_url "你的代理提取接口URL" --request_delay 1.5
```

脚本会在每次访问东方财富前重新提取一个代理 IP，并降低请求速度。

输出目录：

```text
outputs/市场热度/
```

核心文件：

| 文件 | 说明 |
| --- | --- |
| 市场情绪温度计.xlsx | 先看今天能不能做：主线候选板块数、强势板块数、一日游风险板块数和操作建议。 |
| 今日板块热度.xlsx | 查看概念/行业板块的主线可信度、一日游风险、上涨占比、领涨股和主线判断。 |
| 热门板块成份股.xlsx | 查看热板块内的趋势核心初筛分、主线共振分、候选类型和一日游风险提示。 |
| 今日自选池.xlsx | 去重后的候选股票池，按综合观察分排序，可直接作为批量分析输入。 |
| 市场热度错误日志.xlsx | 记录 AkShare 获取某些板块失败的原因。 |

当前自选池不是简单抓每日热股，而是按“市场情绪 → 主线可信度 → 个股趋势核心初筛 → 一日游风险惩罚”排序：

1. 市场情绪温度计先判断今天是“主线较清晰”“局部有主线”“一日游风险偏高”还是“主线不清”。
2. 板块层优先看上涨占比、板块涨幅、换手、领涨股强度，同时惩罚只有少数股票冲高的独苗题材。
3. 个股层优先看成交额、涨幅质量、换手质量、主线共振，降低高换手、高涨幅、弱板块独苗票的排序。
4. `今日自选池.xlsx` 只负责生成观察池，真正能不能买，还要交给 `run_watchlist.py` 和单股 B/S 点、次日确认计划复核。

第二步，批量分析今日自选池：

```bash
python run_watchlist.py --watchlist outputs/市场热度/今日自选池.xlsx --start 2024-01-01 --end 2026-06-30 --limit 80
```

如果只想使用本地 CSV，不希望缺数据时自动下载：

```bash
python run_watchlist.py --watchlist outputs/市场热度/今日自选池.xlsx --start 2024-01-01 --end 2026-06-30 --limit 80 --no_download
```

输出目录：

```text
outputs/自选池分析/
```

核心文件：

| 文件 | 说明 |
| --- | --- |
| 自选池汇总.xlsx | 查看自选池每只股票的最新趋势状态、B/S 点、操作含义和次日计划。 |
| 今日B点候选.xlsx | 只保留当前出现 B0/B1/B2/B3 等 B 点候选的股票。 |
| 今日S点预警.xlsx | 只保留当前触发或接近 S 点的股票。 |
| 自选池运行错误.xlsx | 记录缺少本地数据、下载失败或单股分析失败的股票。 |
| 个股/ | 每只股票的单股策略总览、交易明细、当前状态、历史信号和 B/S 点图。 |

推荐日常流程：

```text
收盘后运行 run_market_heat.py
→ 先看 市场情绪温度计.xlsx
→ 再看 今日板块热度.xlsx 和 今日自选池.xlsx
→ 运行 run_watchlist.py
→ 重点看 今日B点候选.xlsx 和 今日S点预警.xlsx
→ 次日盘中只按确认计划小仓试，不开盘无脑买
```

## 策略理论说明

完整策略理论文档见：

[docs/趋势票BS点策略理论说明.md](docs/趋势票BS点策略理论说明.md)

以后所有策略逻辑变化都会同步更新该文档。

常用参数：

```bash
python run_backtest.py \
  --data_dir data/raw \
  --start 2024-01-01 \
  --end 2026-06-30 \
  --initial_cash 200000 \
  --max_position_pct 0.25 \
  --max_holdings 3 \
  --min_amount_ma20 500000000 \
  --sell_mode half \
  --output_dir outputs
```

输出：

```text
outputs/reports/策略总览.json
outputs/reports/策略总览.xlsx
outputs/reports/交易明细.csv
outputs/reports/交易明细.xlsx
outputs/reports/每日资金曲线.csv
outputs/reports/每日资金曲线.xlsx
outputs/reports/今日B点候选.csv
outputs/reports/今日B点候选.xlsx
outputs/reports/B点统计.csv
outputs/reports/B点统计.xlsx
outputs/reports/参数敏感性分析.csv
outputs/reports/参数敏感性分析.xlsx
outputs/reports/每月收益统计.csv
outputs/reports/每月收益统计.xlsx
outputs/charts/收益曲线.png
outputs/charts/回撤曲线.png
outputs/charts/B点收益对比.png
outputs/charts/参数敏感性热力图.png
outputs/charts/每月收益柱状图.png
```

系统默认输出中文文件名、中文列名和中文信号解释；CSV 均使用 `utf-8-sig`，便于 Excel 直接打开。代码内部仍保留英文变量名，避免影响策略逻辑。

## 中文输出文件说明

| 文件 | 说明 |
| --- | --- |
| 策略总览.json / 策略总览.xlsx | 用于查看整体收益、回撤、胜率、盈利因子等总结果。 |
| 交易明细.csv / 交易明细.xlsx | 用于查看每一笔买卖记录。 |
| 每日资金曲线.csv / 每日资金曲线.xlsx | 用于查看每天账户总资产、现金、持仓市值和回撤。 |
| 今日B点候选.csv / 今日B点候选.xlsx | 用于查看最新一个交易日出现 B1/B2/B3 买点信号的股票，并给出次日盘中确认计划。 |
| B点统计.csv / B点统计.xlsx | 用于比较 B1、B2、B3 哪种买点胜率更高、收益更好。 |
| 参数敏感性分析.csv / 参数敏感性分析.xlsx | 用于比较不同参数组合下的收益、回撤、胜率和交易次数。 |
| 每月收益统计.csv / 每月收益统计.xlsx | 用于查看每个月的策略表现。 |

## 策略诊断

报告会按 B1/B2/B3 买入信号统计交易次数、胜率、平均收益、中位数收益、平均持仓天数、最大盈利、最大亏损、最大回撤和盈亏比。

命令行运行时还会做参数敏感性测试，组合包括：

```text
ma10 回踩范围：1%、2%、3%、5%
ret_60 阈值：10%、20%、30%、50%
amount_ma20 阈值：3亿、5亿、10亿、20亿
止损规则：跌破10日线减半、跌破10日线全卖、跌破20日线全卖
```

`参数敏感性分析.csv` 会输出参数组合、总收益、最大回撤、胜率、交易次数和收益回撤比。

## 测试

```bash
python -m pytest tests
```
