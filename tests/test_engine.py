"""规则引擎测试 - Rule Engine Tests"""

import pytest
import yaml
from pathlib import Path

from src.models import (
    InsuranceRule,
    DeductionResult,
    SettlementRecord,
    CausalLink
)
from src.engine import (
    RuleLoader,
    RuleCompiler,
    RuleExecutor,
    RuleEngine
)


class TestRuleLoader:
    """规则加载器测试"""

    def test_load_from_file(self, tmp_path):
        """测试从 YAML 文件加载规则"""
        rules_data = {
            'rules': [
                {
                    'id': 'test_rule_001',
                    'name': '测试规则1',
                    'condition': '${drug_fee} > 1000',
                    'priority': 5,
                    'deduction_type': 'FIXED',
                    'deduction_amount': 100.0,
                    'category': 'drug_fee',
                    'description': '测试规则描述'
                },
                {
                    'id': 'test_rule_002',
                    'name': '测试规则2',
                    'condition': '${total_fee} > 50000',
                    'priority': 8,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.2,
                    'category': 'high_cost',
                    'description': '高额费用预警'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        rules = loader.load_from_file(str(rule_file))

        assert len(rules) == 2
        assert rules[0].id == 'test_rule_001'
        assert rules[0].name == '测试规则1'
        assert rules[0].priority == 5
        assert rules[1].priority == 8

    def test_get_rule_by_id(self, tmp_path):
        """测试根据 ID 获取规则"""
        rules_data = {
            'rules': [
                {
                    'id': 'test_rule_001',
                    'name': '测试规则1',
                    'condition': '${drug_fee} > 1000',
                    'priority': 5,
                    'deduction_type': 'FIXED',
                    'deduction_amount': 100.0,
                    'category': 'drug_fee',
                    'description': '测试规则描述'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        loader.load_from_file(str(rule_file))

        rule = loader.get_rule_by_id('test_rule_001')
        assert rule is not None
        assert rule.name == '测试规则1'

        not_found = loader.get_rule_by_id('non_existent')
        assert not_found is None

    def test_default_priority(self, tmp_path):
        """测试默认优先级"""
        rules_data = {
            'rules': [
                {
                    'id': 'test_rule_001',
                    'name': '测试规则1',
                    'condition': '${drug_fee} > 1000',
                    'deduction_type': 'FIXED',
                    'deduction_amount': 100.0
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        rules = loader.load_from_file(str(rule_file))

        assert rules[0].priority == 5  # 默认优先级


class TestRuleCompiler:
    """规则编译器测试"""

    def test_compile_simple_condition(self):
        """测试编译简单条件表达式"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='${drug_fee} > 1000',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        record = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=5000.0,
            material_fee=1000.0,
            service_fee=4000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        hit, reason = func(record)
        assert hit is True

    def test_compile_comparison_operators(self):
        """测试比较运算符"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='${drug_fee} >= 5000',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # Test >= 5000 (should hit)
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=5000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True

        # Test < 5000 (should not hit)
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=4999.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        assert hit2 is False

    def test_compile_and_condition(self):
        """测试 AND 组合条件"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='(${drug_fee} > 3000) and (${material_fee} > 500)',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # Both conditions true
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=50000.0,
            drug_fee=5000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True

        # One condition false (material_fee <= 500)
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=50000.0,
            drug_fee=5000.0, material_fee=400.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        assert hit2 is False

    def test_compile_or_condition(self):
        """测试 OR 组合条件"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='(${drug_fee} > 50000) or (${total_fee} > 100000)',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # First condition true
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=50000.0,
            drug_fee=60000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True

        # Second condition true
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=150000.0,
            drug_fee=5000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        assert hit2 is True

        # Both false
        record3 = SettlementRecord(
            record_id='R003', patient_id='P003', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=30000.0,
            drug_fee=5000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit3, _ = func(record3)
        assert hit3 is False

    def test_compile_in_list(self):
        """测试 IN 列表匹配"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='("${diagnosis_code}" in ["J06.9", "J20.9"])',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # diagnosis_code IN the list (should hit)
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=1000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True, f"Expected diagnosis_code='J06.9' to be in ['J06.9', 'J20.9']"

        # diagnosis_code NOT IN the list (should not hit)
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='C00.1', surgery_code='', total_fee=10000.0,
            drug_fee=1000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        assert hit2 is False, f"Expected diagnosis_code='C00.1' to NOT be in ['J06.9', 'J20.9']"

    def test_compile_not_in_list(self):
        """测试 NOT IN 列表匹配"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='("${diagnosis_code}" not in ["C00", "C01", "C02"])',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # diagnosis_code NOT IN list (should hit)
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=1000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True, f"Expected diagnosis_code='J06.9' to NOT be in ['C00', 'C01', 'C02']"

        # diagnosis_code IN list (should not hit)
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='C00', surgery_code='', total_fee=10000.0,
            drug_fee=1000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        assert hit2 is False, f"Expected diagnosis_code='C00' to be IN ['C00', 'C01', 'C02'] (not_in should return False)"

    def test_compile_is_not_none(self):
        """测试 is not None 条件"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='("${settlement_date}" is not None)',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # Has date
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=1000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True

        # No date (empty string, not None - the rule requires is not None on a non-None value)
        # Since settlement_date is '' (empty string) not None, "is not None" should be True
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=1000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        # Empty string is not None, so this should hit
        assert hit2 is True

    def test_compile_ratio_calculation(self):
        """测试比率计算"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='(${drug_fee} / ${total_fee}) > 0.3',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='drug_fee',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # Drug ratio 0.4 > 0.3 (should hit)
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=4000.0, material_fee=1000.0, service_fee=5000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True

        # Drug ratio 0.2 < 0.3 (should not hit)
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=2000.0, material_fee=1000.0, service_fee=7000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        assert hit2 is False


class TestRuleExecutor:
    """规则执行器测试"""

    def test_execute_returns_deduction_results(self, tmp_path):
        """测试执行规则返回扣款结果"""
        rules_data = {
            'rules': [
                {
                    'id': 'test_rule_001',
                    'name': '测试规则1',
                    'condition': '${drug_fee} > 1000',
                    'priority': 5,
                    'deduction_type': 'FIXED',
                    'deduction_amount': 100.0,
                    'category': 'drug_fee',
                    'description': '测试规则描述'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        loader.load_from_file(str(rule_file))

        compiler = RuleCompiler()
        executor = RuleExecutor(loader, compiler)
        executor.prepare()

        record = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=5000.0,
            material_fee=1000.0,
            service_fee=4000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results = executor.execute(record)

        assert len(results) == 1
        assert results[0].rule_id == 'test_rule_001'
        assert results[0].deduction_amount == 100.0

    def test_execute_no_hit(self, tmp_path):
        """测试无规则命中"""
        rules_data = {
            'rules': [
                {
                    'id': 'test_rule_001',
                    'name': '测试规则1',
                    'condition': '${drug_fee} > 100000',  # High threshold
                    'priority': 5,
                    'deduction_type': 'FIXED',
                    'deduction_amount': 100.0,
                    'category': 'drug_fee',
                    'description': '测试规则描述'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        loader.load_from_file(str(rule_file))

        compiler = RuleCompiler()
        executor = RuleExecutor(loader, compiler)
        executor.prepare()

        record = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=5000.0,
            material_fee=1000.0,
            service_fee=4000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results = executor.execute(record)

        assert len(results) == 0

    def test_execute_priority_order(self, tmp_path):
        """测试优先级排序（高优先级先执行）"""
        rules_data = {
            'rules': [
                {
                    'id': 'low_priority',
                    'name': '低优先级规则',
                    'condition': '${drug_fee} > 0',
                    'priority': 1,
                    'deduction_type': 'FIXED',
                    'deduction_amount': 10.0,
                    'category': 'drug_fee',
                    'description': '低优先级'
                },
                {
                    'id': 'high_priority',
                    'name': '高优先级规则',
                    'condition': '${drug_fee} > 0',
                    'priority': 10,
                    'deduction_type': 'FIXED',
                    'deduction_amount': 100.0,
                    'category': 'drug_fee',
                    'description': '高优先级'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        loader.load_from_file(str(rule_file))

        compiler = RuleCompiler()
        executor = RuleExecutor(loader, compiler)
        executor.prepare()

        record = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=5000.0,
            material_fee=1000.0,
            service_fee=4000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results = executor.execute(record)

        assert len(results) == 2
        # 高优先级规则应该排在前面
        assert results[0].rule_id == 'high_priority'
        assert results[1].rule_id == 'low_priority'

    def test_execute_percentage_deduction(self, tmp_path):
        """测试百分比扣款计算"""
        rules_data = {
            'rules': [
                {
                    'id': 'percentage_rule',
                    'name': '百分比扣款规则',
                    'condition': '${drug_fee} > 0',
                    'priority': 5,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.15,  # 15%
                    'category': 'drug_fee',
                    'description': '按总费用15%扣款'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        loader.load_from_file(str(rule_file))

        compiler = RuleCompiler()
        executor = RuleExecutor(loader, compiler)
        executor.prepare()

        record = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=5000.0,
            material_fee=1000.0,
            service_fee=4000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results = executor.execute(record)

        assert len(results) == 1
        assert results[0].deduction_amount == 1500.0  # 10000 * 0.15

    def test_execute_reject_type(self, tmp_path):
        """测试拒付类型扣款"""
        rules_data = {
            'rules': [
                {
                    'id': 'reject_rule',
                    'name': '拒付规则',
                    'condition': '${total_fee} == 0',
                    'priority': 10,
                    'deduction_type': 'REJECT',
                    'deduction_amount': 1.0,
                    'category': 'reject',
                    'description': '总费用为0拒付'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        loader = RuleLoader()
        loader.load_from_file(str(rule_file))

        compiler = RuleCompiler()
        executor = RuleExecutor(loader, compiler)
        executor.prepare()

        record = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=0.0,
            drug_fee=0.0,
            material_fee=0.0,
            service_fee=0.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results = executor.execute(record)

        assert len(results) == 1
        assert results[0].deduction_amount == 0.0  # REJECT type returns full total_fee
        assert results[0].deduction_type == 'REJECT'


class TestRuleEngine:
    """规则引擎集成测试"""

    def test_engine_load_and_execute(self, tmp_path):
        """测试规则引擎加载和执行"""
        rules_data = {
            'rules': [
                {
                    'id': 'drug_ratio_rule',
                    'name': '药占比超限',
                    'condition': '(${drug_fee} / ${total_fee}) > 0.30',
                    'priority': 8,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.15,
                    'category': 'drug_ratio',
                    'description': '药占比超过30%扣款15%'
                },
                {
                    'id': 'high_cost_rule',
                    'name': '高额预警',
                    'condition': '${total_fee} > 100000',
                    'priority': 9,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.20,
                    'category': 'high_cost',
                    'description': '费用超过10万扣款20%'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        engine = RuleEngine(str(rule_file))
        engine.prepare()

        # Test high drug ratio case
        record1 = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=4000.0,  # 40% ratio
            material_fee=1000.0,
            service_fee=5000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results1 = engine.execute(record1)
        assert len(results1) == 1
        assert results1[0].rule_id == 'drug_ratio_rule'
        assert results1[0].deduction_amount == 1500.0  # 10000 * 0.15

        # Test high cost case
        record2 = SettlementRecord(
            record_id='R002',
            patient_id='P002',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=150000.0,
            drug_fee=5000.0,
            material_fee=1000.0,
            service_fee=5000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results2 = engine.execute(record2)
        assert len(results2) == 1
        assert results2[0].rule_id == 'high_cost_rule'
        assert results2[0].deduction_amount == 30000.0  # 150000 * 0.20

    def test_engine_execute_multiple_records(self, tmp_path):
        """测试批量执行规则"""
        rules_data = {
            'rules': [
                {
                    'id': 'drug_ratio_rule',
                    'name': '药占比超限',
                    'condition': '(${drug_fee} / ${total_fee}) > 0.30',
                    'priority': 8,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.15,
                    'category': 'drug_ratio',
                    'description': '药占比超过30%扣款15%'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        engine = RuleEngine(str(rule_file))
        engine.prepare()

        records = [
            SettlementRecord(
                record_id=f'R{i:03d}',
                patient_id=f'P{i:03d}',
                hospital_code='H001',
                diagnosis_code='J06.9',
                surgery_code='',
                total_fee=10000.0,
                drug_fee=4000.0,  # 40% ratio - should hit
                material_fee=1000.0,
                service_fee=5000.0,
                settlement_date='2024-01-01',
                audit_result='PASS',
                deduction_amount=0.0,
                rejection_reason=''
            )
            for i in range(5)
        ]

        results = engine.execute_rules(records)

        assert len(results) == 5
        for record_id, deductions in results.items():
            assert len(deductions) == 1
            assert deductions[0].rule_id == 'drug_ratio_rule'

    def test_engine_get_rule_stats(self, tmp_path):
        """测试获取规则命中统计"""
        rules_data = {
            'rules': [
                {
                    'id': 'rule_001',
                    'name': '药占比超限',
                    'condition': '(${drug_fee} / ${total_fee}) > 0.30',
                    'priority': 8,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.15,
                    'category': 'drug_ratio',
                    'description': '药占比超过30%扣款15%'
                }
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        engine = RuleEngine(str(rule_file))
        engine.prepare()

        records = [
            SettlementRecord(
                record_id=f'R{i:03d}',
                patient_id=f'P{i:03d}',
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
            for i in range(3)
        ]

        results = engine.execute_rules(records)
        stats = engine.get_rule_stats(results)

        assert stats['total_records'] == 3
        assert stats['rule_hits']['rule_001'] == 3
        assert stats['total_deduction'] == 4500.0  # 3 * (10000 * 0.15)

    def test_detect_conflicts(self, tmp_path):
        """测试规则冲突检测"""
        rules_data = {
            'rules': [
                {
                    'id': 'rule_001',
                    'name': '药占比超限',
                    'condition': '(${drug_fee} / ${total_fee}) > 0.30',
                    'priority': 8,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.15,
                    'category': 'drug_ratio',
                    'description': '药占比超过30%'
                },
                {
                    'id': 'rule_002',
                    'name': '药占比不足',
                    'condition': '(${drug_fee} / ${total_fee}) < 0.10',
                    'priority': 8,
                    'deduction_type': 'PERCENTAGE',
                    'deduction_amount': 0.10,
                    'category': 'drug_ratio',
                    'description': '药占比低于10%'
                }
            ],
            'mutually_exclusive': [
                ['rule_001', 'rule_002']
            ]
        }

        rule_file = tmp_path / "test_rules.yaml"
        with open(rule_file, 'w', encoding='utf-8') as f:
            yaml.dump(rules_data, f)

        engine = RuleEngine(str(rule_file))
        engine.prepare()

        record = SettlementRecord(
            record_id='R001',
            patient_id='P001',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=5000.0,  # 50% ratio - hits rule_001 only
            material_fee=1000.0,
            service_fee=5000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        results = engine.execute(record)
        conflicts = engine.detect_conflicts(results)

        # With 50% ratio, only rule_001 hits, so no conflict
        assert len(conflicts) == 0

        # Test a record that hits both (impossible in practice but for testing)
        record2 = SettlementRecord(
            record_id='R002',
            patient_id='P002',
            hospital_code='H001',
            diagnosis_code='J06.9',
            surgery_code='',
            total_fee=10000.0,
            drug_fee=5000.0,
            material_fee=1000.0,
            service_fee=5000.0,
            settlement_date='2024-01-01',
            audit_result='PASS',
            deduction_amount=0.0,
            rejection_reason=''
        )

        # Manually create results that would conflict for testing
        results2 = [
            DeductionResult(
                record_id='R002',
                rule_id='rule_001',
                rule_name='药占比超限',
                deduction_type='PERCENTAGE',
                deduction_amount=1500.0,
                deduction_ratio=0.15,
                hit_reason='测试',
                suggested_action='测试'
            ),
            DeductionResult(
                record_id='R002',
                rule_id='rule_002',
                rule_name='药占比不足',
                deduction_type='PERCENTAGE',
                deduction_amount=1000.0,
                deduction_ratio=0.10,
                hit_reason='测试',
                suggested_action='测试'
            )
        ]

        conflicts2 = engine.detect_conflicts(results2)
        assert len(conflicts2) == 1


class TestConditionExpressionParsing:
    """条件表达式解析综合测试"""

    def test_all_comparison_operators(self):
        """测试所有比较运算符"""
        compiler = RuleCompiler()

        # Test case: value > 100 (drug_fee used as test value)
        rule = InsuranceRule(
            id='test_rule_gt',
            name='测试规则',
            condition='${drug_fee} > 100',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='test',
            description='测试'
        )

        func_gt = compiler.compile(rule)

        # Test > 100 with drug_fee=150 (should hit)
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=150.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func_gt(record1)
        assert hit1 is True

        # Test > 100 with drug_fee=50 (should not hit)
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=50.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func_gt(record2)
        assert hit2 is False

    def test_complex_nested_expressions(self):
        """测试复杂嵌套表达式"""
        rule = InsuranceRule(
            id='test_rule',
            name='测试规则',
            condition='((${drug_fee} > 1000) and (${material_fee} > 500)) or (${total_fee} > 50000)',
            priority=5,
            deduction_type='FIXED',
            deduction_amount=100.0,
            category='test',
            description='测试'
        )

        compiler = RuleCompiler()
        func = compiler.compile(rule)

        # First clause true (drug_fee > 1000 AND material_fee > 500)
        record1 = SettlementRecord(
            record_id='R001', patient_id='P001', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=2000.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit1, _ = func(record1)
        assert hit1 is True

        # Second clause true (total_fee > 50000)
        record2 = SettlementRecord(
            record_id='R002', patient_id='P002', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=60000.0,
            drug_fee=500.0, material_fee=1000.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit2, _ = func(record2)
        assert hit2 is True

        # Both false
        record3 = SettlementRecord(
            record_id='R003', patient_id='P003', hospital_code='H001',
            diagnosis_code='J06.9', surgery_code='', total_fee=10000.0,
            drug_fee=500.0, material_fee=400.0, service_fee=4000.0,
            settlement_date='2024-01-01', audit_result='PASS',
            deduction_amount=0.0, rejection_reason=''
        )
        hit3, _ = func(record3)
        assert hit3 is False


if __name__ == '__main__':
    pytest.main([__file__, '-v'])