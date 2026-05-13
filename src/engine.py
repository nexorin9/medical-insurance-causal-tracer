"""规则引擎 - Rule Engine"""

import re
import yaml
from pathlib import Path
from typing import List, Dict, Any, Optional, Callable
from dataclasses import dataclass

from .models import InsuranceRule, DeductionResult, SettlementRecord


class RuleLoader:
    """规则加载器 - 从 YAML 文件加载规则"""

    def __init__(self):
        self.rules: List[InsuranceRule] = []
        self.mutually_exclusive: List[List[str]] = []
        self.categories: Dict[str, Dict[str, str]] = {}

    def load_from_file(self, file_path: str) -> List[InsuranceRule]:
        """从 YAML 文件加载规则"""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Rule file not found: {file_path}")

        with open(path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)

        self.rules = []
        self.mutually_exclusive = data.get('mutually_exclusive', [])
        self.categories = data.get('categories', {})

        for rule_data in data.get('rules', []):
            # Map YAML field names to InsuranceRule field names
            rule = InsuranceRule(
                id=rule_data['id'],
                name=rule_data['name'],
                condition=rule_data['condition'],
                priority=rule_data.get('priority', 5),
                deduction_type=rule_data.get('deduction_type', 'FIXED').upper(),
                deduction_amount=rule_data.get('deduction_amount', 0.0),
                category=rule_data.get('category', ''),
                description=rule_data.get('description', ''),
                enabled=True
            )
            self.rules.append(rule)

        return self.rules

    def get_rules(self) -> List[InsuranceRule]:
        """获取所有已加载的规则"""
        return self.rules

    def get_rule_by_id(self, rule_id: str) -> Optional[InsuranceRule]:
        """根据 ID 获取规则"""
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        return None

    def get_mutually_exclusive(self) -> List[List[str]]:
        """获取互斥规则对列表"""
        return self.mutually_exclusive

    def get_category_info(self, category: str) -> Optional[Dict[str, str]]:
        """获取规则分类信息"""
        return self.categories.get(category)


class RuleCompiler:
    """规则编译器 - 将 YAML 条件表达式编译为可执行函数"""

    def __init__(self):
        self.compiled_rules: Dict[str, Callable] = {}

    def compile(self, rule: InsuranceRule) -> Callable:
        """编译单个规则的条件表达式为可执行函数"""
        condition = rule.condition
        func = self._compile_expression(condition, rule.id)
        self.compiled_rules[rule.id] = func
        return func

    def _compile_expression(self, condition: str, rule_id: str) -> Callable:
        """将条件表达式编译为可执行函数"""
        # 创建安全的求值函数
        def evaluate(record: SettlementRecord) -> tuple[bool, str]:
            """评估规则条件，返回 (是否命中, 命中原因)"""
            try:
                # 构建求值上下文
                context = self._build_context(record)

                # 处理 "field" is not None 形式
                condition_processed = self._preprocess_condition(condition, context)
                if condition_processed is None:
                    return False, ""

                # 使用受限环境求值
                result = self._safe_eval(condition_processed, context)
                return result, condition_processed
            except Exception as e:
                return False, f"评估错误: {str(e)}"

        return evaluate

    def _preprocess_condition(self, condition: str, context: Dict[str, Any]) -> Optional[str]:
        """预处理条件表达式，处理特殊的语法"""
        # 处理 "is not None" 形式
        none_pattern = r'"(\$\{[^}]+\})"\s+is\s+not\s+None'
        match = re.search(none_pattern, condition)
        if match:
            field_ref = match.group(1)
            field_name = self._extract_field_name(field_ref)
            value = context.get(field_name)
            if value is not None:
                # 替换整个 "field" is not None 为 True
                pattern = r'"\$\{' + re.escape(field_name) + r'\}"\s+is\s+not\s+None'
                return re.sub(pattern, 'True', condition)
            else:
                return 'False'

        # 处理 "in [...]" 形式
        in_pattern = r'"(\$\{[^}]+\})"\s+in\s+(\[[^\]]+\])'
        in_match = re.search(in_pattern, condition)
        if in_match:
            field_ref = in_match.group(1)
            list_content = in_match.group(2)
            field_name = self._extract_field_name(field_ref)
            value = context.get(field_name)

            # 替换整个 in 表达式
            in_replacement = f'_in_list({field_ref}, {list_content})'
            condition = re.sub(in_pattern, in_replacement, condition)

        # 处理 "not in [...]" 形式
        not_in_pattern = r'"(\$\{[^}]+\})"\s+not\s+in\s+(\[[^\]]+\])'
        not_in_match = re.search(not_in_pattern, condition)
        if not_in_match:
            field_ref = not_in_match.group(1)
            list_content = not_in_match.group(2)
            field_name = self._extract_field_name(field_ref)

            not_in_replacement = f'_not_in_list({field_ref}, {list_content})'
            condition = re.sub(not_in_pattern, not_in_replacement, condition)

        return condition

    def _build_context(self, record: SettlementRecord) -> Dict[str, Any]:
        """构建求值上下文"""
        context = {
            # 基本字段
            'record_id': record.record_id,
            'patient_id': record.patient_id,
            'hospital_code': record.hospital_code,
            'diagnosis_code': record.diagnosis_code,
            'surgery_code': record.surgery_code,
            'total_fee': record.total_fee,
            'drug_fee': record.drug_fee,
            'material_fee': record.material_fee,
            'service_fee': record.service_fee,
            'settlement_date': record.settlement_date,
            'deduction_amount': record.deduction_amount,
            # 计算属性
            'drug_ratio': record.drug_ratio,
        }

        # 处理额外字段（从 record 属性或字典中获取）
        extra_fields = ['antibiotic_days', 'injection_days', 'high_cost_drug_used',
                       'surgery_diagnosis_codes', 'major_procedure_count', 'procedure_count',
                       'hospital_days', 'tcm_fee', 'duplicate_records']

        for field in extra_fields:
            if hasattr(record, field):
                context[field] = getattr(record, field)
            else:
                context[field] = None

        return context

    def _safe_eval(self, expression: str, context: Dict[str, Any]) -> bool:
        """安全地求值表达式"""
        # 替换字段引用 ${field_name} 为 context[field_name]
        def replace_field_ref(match):
            field_name = match.group(1)
            return f"context['{field_name}']"

        # 替换 ${...} 形式的字段引用
        processed_expr = re.sub(r'\$\{([^}]+)\}', replace_field_ref, expression)

        # 添加辅助函数到 context
        # _in_list 和 _not_in_list 接收实际值而非字段引用
        context['_in_list'] = lambda val, lst: val in lst if val is not None else False
        context['_not_in_list'] = lambda val, lst: val not in lst if val is not None else True

        # 使用 eval 求值（限制为只支持基本运算和比较）
        allowed_names = {
            'True': True, 'False': False, 'None': None,
            'abs': abs, 'min': min, 'max': max,
            '_in_list': context['_in_list'],
            '_not_in_list': context['_not_in_list'],
        }
        allowed_names.update(context)
        # 确保 context 字典本身也在作用域中
        allowed_names['context'] = context

        try:
            result = eval(processed_expr, {"__builtins__": {}}, allowed_names)
            return bool(result)
        except Exception:
            return False

    def _extract_field_name(self, field_ref: str) -> str:
        """从字段引用中提取字段名"""
        # 从 ${field_name} 中提取 field_name
        match = re.match(r'\$\{([^}]+)\}', field_ref)
        if match:
            return match.group(1)
        return field_ref.strip('"\'')


class RuleExecutor:
    """规则执行器 - 执行规则并返回命中结果"""

    def __init__(self, loader: RuleLoader, compiler: RuleCompiler):
        self.loader = loader
        self.compiler = compiler
        self.compiled_funcs: Dict[str, Callable] = {}

    def prepare(self):
        """准备规则（编译所有规则）"""
        for rule in self.loader.get_rules():
            if rule.enabled:
                self.compiled_funcs[rule.id] = self.compiler.compile(rule)

    def execute(self, record: SettlementRecord) -> List[DeductionResult]:
        """执行所有规则，返回命中的规则结果列表"""
        results = []

        # 按优先级排序（高优先级先执行）
        sorted_rules = sorted(
            self.loader.get_rules(),
            key=lambda r: r.priority,
            reverse=True
        )

        for rule in sorted_rules:
            if not rule.enabled:
                continue

            if rule.id not in self.compiled_funcs:
                continue

            try:
                func = self.compiled_funcs[rule.id]
                hit, reason = func(record)

                if hit:
                    # 计算扣款金额
                    deduction = self._calculate_deduction(record, rule)
                    result = DeductionResult(
                        record_id=record.record_id,
                        rule_id=rule.id,
                        rule_name=rule.name,
                        deduction_type=rule.deduction_type,
                        deduction_amount=deduction,
                        deduction_ratio=rule.deduction_ratio if hasattr(rule, 'deduction_ratio') else 0.0,
                        hit_reason=self._generate_hit_reason(rule, record),
                        suggested_action=rule.description
                    )
                    results.append(result)
            except Exception as e:
                # 规则执行失败，跳过
                continue

        return results

    def execute_single(self, record: SettlementRecord, rule: InsuranceRule) -> Optional[DeductionResult]:
        """执行单个规则"""
        if rule.id not in self.compiled_funcs:
            func = self.compiler.compile(rule)
            self.compiled_funcs[rule.id] = func
        else:
            func = self.compiled_funcs[rule.id]

        hit, reason = func(record)

        if hit:
            deduction = self._calculate_deduction(record, rule)
            return DeductionResult(
                record_id=record.record_id,
                rule_id=rule.id,
                rule_name=rule.name,
                deduction_type=rule.deduction_type,
                deduction_amount=deduction,
                deduction_ratio=rule.deduction_ratio if hasattr(rule, 'deduction_ratio') else 0.0,
                hit_reason=self._generate_hit_reason(rule, record),
                suggested_action=rule.description
            )

        return None

    def _calculate_deduction(self, record: SettlementRecord, rule: InsuranceRule) -> float:
        """计算扣款金额"""
        if rule.deduction_type == 'FIXED':
            return rule.deduction_amount
        elif rule.deduction_type == 'PERCENTAGE':
            return record.total_fee * rule.deduction_amount
        elif rule.deduction_type == 'REJECT':
            return record.total_fee  # 拒付全部
        else:
            return 0.0

    def _generate_hit_reason(self, rule: InsuranceRule, record: SettlementRecord) -> str:
        """生成命中原因描述"""
        reasons = []

        # 添加规则名称
        reasons.append(f"规则「{rule.name}」命中")

        # 添加条件描述
        reasons.append(f"条件: {rule.condition}")

        # 添加相关数值
        if 'drug_fee' in rule.condition or 'drug_ratio' in rule.condition:
            reasons.append(f"药品费用: {record.drug_fee:.2f}元 (药占比: {record.drug_ratio:.1%})")

        if 'total_fee' in rule.condition:
            reasons.append(f"总费用: {record.total_fee:.2f}元")

        if 'material_fee' in rule.condition:
            reasons.append(f"耗材费用: {record.material_fee:.2f}元")

        return "; ".join(reasons)


class RuleEngine:
    """规则引擎 - 整合加载、编译、执行"""

    def __init__(self, rules_path: Optional[str] = None):
        self.loader = RuleLoader()
        self.compiler = RuleCompiler()
        self.executor = RuleExecutor(self.loader, self.compiler)
        self._prepared = False

        if rules_path:
            self.load_rules(rules_path)

    def load_rules(self, rules_path: str):
        """加载规则文件"""
        self.loader.load_from_file(rules_path)
        self._prepared = False

    def prepare(self):
        """准备规则引擎"""
        self.executor.prepare()
        self._prepared = True

    def execute(self, record: SettlementRecord) -> List[DeductionResult]:
        """执行规则并返回命中结果"""
        if not self._prepared:
            self.prepare()
        return self.executor.execute(record)

    def execute_rules(self, records: List[SettlementRecord]) -> Dict[str, List[DeductionResult]]:
        """为多个结算记录执行规则"""
        if not self._prepared:
            self.prepare()

        results = {}
        for record in records:
            results[record.record_id] = self.executor.execute(record)

        return results

    def get_rule_stats(self, results: Dict[str, List[DeductionResult]]) -> Dict[str, Any]:
        """获取规则命中统计"""
        rule_hit_count: Dict[str, int] = {}
        total_deduction = 0.0

        for record_id, deductions in results.items():
            for ded in deductions:
                rule_hit_count[ded.rule_id] = rule_hit_count.get(ded.rule_id, 0) + 1
                total_deduction += ded.deduction_amount

        return {
            'rule_hits': rule_hit_count,
            'total_deduction': total_deduction,
            'total_records': len(results)
        }

    def detect_conflicts(self, results: List[DeductionResult]) -> List[tuple[DeductionResult, DeductionResult]]:
        """检测规则冲突（同时命中互斥规则）"""
        conflicts = []
        exclusive_pairs = self.loader.get_mutually_exclusive()

        for i, result1 in enumerate(results):
            for result2 in results[i+1:]:
                for pair in exclusive_pairs:
                    if (result1.rule_id, result2.rule_id) in [(pair[0], pair[1]), (pair[1], pair[0])]:
                        conflicts.append((result1, result2))

        return conflicts