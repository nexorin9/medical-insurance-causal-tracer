"""pytest 配置和共享 fixtures"""

import pytest
import sys
from pathlib import Path

# 将 src 目录添加到 Python 路径
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))


@pytest.fixture
def sample_record():
    """提供示例结算记录"""
    from src.models import SettlementRecord

    return SettlementRecord(
        record_id='R001',
        patient_id='P001',
        hospital_code='H001',
        diagnosis_code='J06.9',
        surgery_code='',
        total_fee=10000.0,
        drug_fee=4000.0,
        material_fee=1000.0,
        service_fee=5000.0,
        settlement_date='2024-01-01',
        audit_result='PASS',
        deduction_amount=0.0,
        rejection_reason=''
    )


@pytest.fixture
def sample_rules_data():
    """提供示例规则数据"""
    return {
        'rules': [
            {
                'id': 'rule_001',
                'name': '药占比超限预警',
                'category': 'drug_ratio',
                'condition': '(${drug_fee} / ${total_fee}) > 0.30',
                'priority': 8,
                'deduction_type': 'PERCENTAGE',
                'deduction_amount': 0.15,
                'description': '药品费用占住院总费用比例超过30%'
            },
            {
                'id': 'rule_002',
                'name': '高额费用预警',
                'category': 'high_cost',
                'condition': '${total_fee} > 100000',
                'priority': 9,
                'deduction_type': 'PERCENTAGE',
                'deduction_amount': 0.20,
                'description': '单次住院总费用超过10万元'
            }
        ],
        'mutually_exclusive': [],
        'categories': {}
    }
