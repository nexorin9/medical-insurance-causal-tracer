# 医保扣款因果追溯引擎 (Medical Insurance Causal Tracer)

输入医保结算结果（被扣/被拒的结算记录），反向追溯并可视化「哪条审核规则导致了这笔钱被扣」，输出按规则命中的因果链路图。对口医保办、医务处。

与传统对账工具不同：不只展示差异数字，而是解释原因。

## 核心功能

- **因果追溯**：输入结算记录，追溯导致扣款/拒付的规则链路
- **规则引擎**：支持 YAML 格式的医保审核规则定义
- **CLI 工具**：丰富的命令行交互，支持导入、查询、追溯、导出
- **HTML 报告**：可视化因果链路图，支持批量报告生成
- **数据持久化**：SQLite 存储，支持历史追溯和统计分析

## 技术栈

- Python 3.10+
- SQLite（数据持久化）
- Rich CLI（交互式命令行）
- Jinja2（模板渲染）
- Pandas（数据处理）
- PyYAML（规则配置）

## 安装

```bash
# 克隆项目
git clone <repository-url>
cd medical-insurance-causal-tracer

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

## 快速开始

### 1. 导入结算数据

```bash
python -m src.cli import data/sample_insurance_claims.csv
```

### 2. 导入审核规则

```bash
python -m src.cli rules data/sample_rules.yaml
```

### 3. 追溯扣款原因

```bash
# 追溯指定记录
python -m src.cli trace <record_id>

# 导出 HTML 报告
python -m src.cli export --record-id <record_id> --format html
```

### 4. 查看统计

```bash
# 查看整体扣款统计
python -m src.cli stats

# 按科室查看扣款情况
python -m src.cli dept
```

## 命令参考

| 命令 | 说明 |
|------|------|
| `import <file>` | 导入结算数据 CSV |
| `rules <file>` | 导入规则 YAML |
| `trace <record_id>` | 追溯指定记录的扣款原因 |
| `export` | 导出报告（HTML/JSON/CSV） |
| `list` | 查看已导入的结算记录 |
| `stats` | 查看扣款统计 |
| `dept` | 按科室聚合的扣款视图 |
| `history` | 查询历史追溯结果 |
| `demo` | 使用内置 mock 数据演示 |
| `debug` | 调试模式（查看规则匹配过程） |

## 项目结构

```
medical-insurance-causal-tracer/
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── models.py      # 数据模型
│   ├── engine.py      # 规则引擎
│   ├── tracer.py      # 因果追溯器
│   ├── storage.py     # SQLite 存储
│   ├── cli.py         # CLI 工具
│   └── report.py      # 报告生成器
├── data/
│   ├── sample_rules.yaml          # 示例规则
│   └── sample_insurance_claims.csv  # 示例数据
├── templates/
│   ├── causal_report.html         # HTML 报告模板
│   └── causal_graph_visualizer.html  # 交互式因果图
├── tests/
│   ├── test_engine.py
│   ├── test_tracer.py
│   └── test_cli.py
├── .gitignore
├── requirements.txt
├── config.yaml
└── README.md
```

## 规则格式

规则使用 YAML 格式定义：

```yaml
rules:
  - id: R001
    name: "药占比超限"
    condition: "${drug_fee} / ${total_fee} > 0.3"
    priority: 10
    deduction_type: "PERCENTAGE"
    deduction_amount: 0.15
    description: "药品费用占比超过 30%"

  - id: R002
    name: "频次超限"
    condition: "${prescription_count} > ${max_prescriptions}"
    priority: 8
    deduction_type: "FIXED"
    deduction_amount: 500
```

## 配置

项目使用 `config.yaml` 配置文件：

```yaml
database:
  path: "data/insurance.db"

logging:
  level: "INFO"
  path: "logs/"

rules:
  default_path: "data/sample_rules.yaml"

reports:
  output_dir: "output/"
```

## 开发

```bash
# 运行测试
pytest tests/ -v

# 运行测试覆盖率
pytest --cov=src tests/

# 代码格式化
ruff format src/

# lint 检查
ruff check src/
```

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |