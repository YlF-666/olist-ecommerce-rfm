# Olist 巴西电商 RFM 分析

使用 Olist 公开电商数据完成客户 RFM 分析、客户分群和探索性数据分析（EDA）。分析实现基于 pandas、NumPy、Matplotlib 和 Seaborn，使用 Jupyter Notebook 分步运行。

## 项目结构

```text
.
├── analysis.py                  # 数据读取、关联、清洗和 RFM 函数
├── data/                         # Olist 原始 CSV 数据
├── images/                       # 分析图表输出
├── notebook/
│   ├── 01_data_preparation.ipynb
│   ├── 02_rfm_segmentation.ipynb
│   └── 03_eda_visualizations.ipynb
├── report.md                     # 分析结论与业务建议
├── pyproject.toml                # uv 项目和依赖配置
└── uv.lock                       # 锁定依赖版本
```

## 环境与运行

项目使用 Python 3.11（`pyproject.toml` 限定为 `>=3.11,<3.12`）和 uv 管理依赖。

```powershell
# 安装 uv（如尚未安装）
pip install uv

# 在项目根目录同步环境
uv sync

# 如需手动添加分析和 Notebook 依赖
uv add pandas numpy matplotlib seaborn jupyter

# 启动 JupyterLab
uv run jupyter lab
```

按顺序打开并运行 `notebook/` 中的三个 Notebook：

1. `01_data_preparation.ipynb`：加载 7 张 CSV，解析日期并生成商品行与订单级分析表。
2. `02_rfm_segmentation.ipynb`：计算客户 RFM 指标、评分和客户分群。
3. `03_eda_visualizations.ipynb`：执行 EDA 并将图表保存到 `images/`。

所有命令均从项目根目录运行。Notebook 依赖项目根目录下的 `analysis.py` 和 `data/`。

## 数据集说明

将 Olist 巴西电商公开数据集 CSV 放入 `data/`，需要以下文件：

| 文件 | 用途 |
|---|---|
| `olist_customers_dataset.csv` | 客户 ID、客户唯一 ID、城市和州 |
| `olist_orders_dataset.csv` | 订单状态及下单、审批、配送时间 |
| `olist_order_items_dataset.csv` | 订单商品、价格和运费 |
| `olist_order_payments_dataset.csv` | 支付方式、分期和支付金额 |
| `olist_order_reviews_dataset.csv` | 评分及评论 |
| `olist_products_dataset.csv` | 商品属性与葡萄牙语类目 |
| `product_category_name_translation.csv` | 商品类目英文翻译 |

数据集不包含在项目中时，请从官方公开数据来源获取后放入上述目录；本项目不会自动下载数据。

## 口径说明

- 订单级汇总保留所有订单；销售/RFM 交易仅使用状态为 `delivered`、有客户交付时间、事件日期顺序合理且包含商品行的订单。
- RFM 用 `customer_unique_id` 归并同一客户的订单。F 为有效订单数，M 为订单支付表中的 `payment_value` 之和。
- RFM 快照默认为全量订单最晚下单日的次日；这让取消订单也参与确定数据观察窗口，但不会把取消订单计入购买次数或金额。
- R/F/M 采用百分位五档评分，分数为 1–5；并列指标值保留同分。具体分群优先级和规则见 [analysis.py](analysis.py)。
- 缺失日期解析为 `NaT` 并保留在数据中；无法用于有效成交分析的订单会被标记，不会静默混入销售额。

## 输出

- [分析报告](report.md)
- [RFM 分布图](images/rfm_distributions.png)
- [客户分群占比图](images/customer_segment_share.png)
- [月度销售趋势图](images/monthly_sales_trend.png)
- [支付方式与品类销量图](images/payment_and_category_sales.png)
- [客户地域分布图](images/customer_geography.png)
- [评分分布图](images/review_score_distribution.png)
