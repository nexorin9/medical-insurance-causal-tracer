"""项目全局配置 - Project Global Configuration"""

import os
from pathlib import Path

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent

# 数据目录
DATA_DIR = PROJECT_ROOT / "data"
TEMPLATES_DIR = PROJECT_ROOT / "templates"
LOGS_DIR = PROJECT_ROOT / "logs"

# 数据库
DATABASE_PATH = os.environ.get("DATABASE_PATH", str(DATA_DIR / "insurance_tracer.db"))

# 默认规则文件
DEFAULT_RULES_PATH = os.environ.get("DEFAULT_RULES_PATH", str(DATA_DIR / "sample_rules.yaml"))

# 日志配置
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# 报告输出目录
REPORTS_DIR = PROJECT_ROOT / "reports"

# 规则引擎配置
RULE_PRIORITY_MAX = 10
RULE_PRIORITY_MIN = 1

# 置信度配置
CONFIDENCE_BASE = 80  # 基础置信度
CONFIDENCE_BONUS = 10  # 历史命中率 bonus
CONFIDENCE_PENALTY = 5  # 条件模糊惩罚

# 确保目录存在
DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)