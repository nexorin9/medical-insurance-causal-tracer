# Medical Insurance Causal Tracer

Input medical insurance settlement results (settlements that were deducted or rejected), perform reverse tracing and visualization of "which audit rule caused this money to be deducted", and output a causal chain graph organized by rule hits. Designed for the Medical Insurance Office and Medical Affairs Department.

Different from traditional reconciliation tools: not only displaying difference numbers, but explaining the reasons.

## Core Features

- **Causal Tracing**: Input settlement records to trace the rule chain leading to deductions/rejections
- **Rule Engine**: Supports YAML-formatted medical insurance audit rule definitions
- **CLI Tool**: Rich command-line interaction supporting import, query, tracing, and export
- **HTML Report**: Visualized causal chain graph with batch report generation support
- **Data Persistence**: SQLite storage supporting historical tracing and statistical analysis

## Tech Stack

- Python 3.10+
- SQLite (data persistence)
- Rich CLI (interactive command line)
- Jinja2 (template rendering)
- Pandas (data processing)
- PyYAML (rule configuration)

## Installation

```bash
# Clone the project
git clone <repository-url>
cd medical-insurance-causal-tracer

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
```

## Quick Start

### 1. Import Settlement Data

```bash
python -m src.cli import data/sample_insurance_claims.csv
```

### 2. Import Audit Rules

```bash
python -m src.cli rules data/sample_rules.yaml
```

### 3. Trace Deduction Reasons

```bash
# Trace a specific record
python -m src.cli trace <record_id>

# Export HTML report
python -m src.cli export --record-id <record_id> --format html
```

### 4. View Statistics

```bash
# View overall deduction statistics
python -m src.cli stats

# View deductions by department
python -m src.cli dept
```

## Command Reference

| Command | Description |
|---------|-------------|
| `import <file>` | Import settlement data CSV |
| `rules <file>` | Import rules YAML |
| `trace <record_id>` | Trace deduction reasons for a specific record |
| `export` | Export reports (HTML/JSON/CSV) |
| `list` | View imported settlement records |
| `stats` | View deduction statistics |
| `dept` | Department-aggregated deduction view |
| `history` | Query historical tracing results |
| `demo` | Demo with built-in mock data |
| `debug` | Debug mode (view rule matching process) |

## Project Structure

```
medical-insurance-causal-tracer/
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── models.py      # Data models
│   ├── engine.py      # Rule engine
│   ├── tracer.py      # Causal tracer
│   ├── storage.py     # SQLite storage
│   ├── cli.py         # CLI tool
│   └── report.py      # Report generator
├── data/
│   ├── sample_rules.yaml          # Sample rules
│   └── sample_insurance_claims.csv  # Sample data
├── templates/
│   ├── causal_report.html         # HTML report template
│   └── causal_graph_visualizer.html  # Interactive causal graph
├── tests/
│   ├── test_engine.py
│   ├── test_tracer.py
│   └── test_cli.py
├── .gitignore
├── requirements.txt
├── config.yaml
└── README.md
```

## Rule Format

Rules are defined in YAML format:

```yaml
rules:
  - id: R001
    name: "Drug ratio exceeded"
    condition: "${drug_fee} / ${total_fee} > 0.3"
    priority: 10
    deduction_type: "PERCENTAGE"
    deduction_amount: 0.15
    description: "Drug costs exceed 30% of total"

  - id: R002
    name: "Frequency limit exceeded"
    condition: "${prescription_count} > ${max_prescriptions}"
    priority: 8
    deduction_type: "FIXED"
    deduction_amount: 500
```

## Configuration

The project uses a `config.yaml` configuration file:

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

## Development

```bash
# Run tests
pytest tests/ -v

# Run test coverage
pytest --cov=src tests/

# Code formatting
ruff format src/

# Lint check
ruff check src/
```