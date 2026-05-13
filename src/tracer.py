"""因果追溯器 - Causal Tracer"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field

from .models import (
    SettlementRecord,
    DeductionResult,
    InsuranceRule,
    CausalLink,
    CausalGraph
)
from .engine import RuleEngine


@dataclass
class CausalNode:
    """因果节点"""
    node_id: str
    node_type: str  # ROOT, INTERMEDIATE, LEAF
    rule_id: Optional[str] = None
    rule_name: str = ""
    condition_result: bool = False
    hit_reason: str = ""
    deduction_impact: float = 0.0
    confidence: float = 80.0
    suggested_action: str = ""
    parent_nodes: List[str] = field(default_factory=list)
    child_nodes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            'node_id': self.node_id,
            'node_type': self.node_type,
            'rule_id': self.rule_id,
            'rule_name': self.rule_name,
            'condition_result': self.condition_result,
            'hit_reason': self.hit_reason,
            'deduction_impact': self.deduction_impact,
            'confidence': self.confidence,
            'suggested_action': self.suggested_action,
            'parent_nodes': self.parent_nodes,
            'child_nodes': self.child_nodes
        }


class CausalTracer:
    """因果追溯器"""

    def __init__(self, engine: RuleEngine):
        self.engine = engine
        self.node_counter = 0

    def trace(self, record: SettlementRecord) -> CausalGraph:
        """追溯结算记录的扣款原因链"""
        self.node_counter = 0

        # 创建根节点（原始结算记录）
        root_node = CausalNode(
            node_id=self._generate_node_id(),
            node_type="ROOT",
            rule_id=None,
            rule_name="结算记录",
            condition_result=True,
            hit_reason=f"结算ID: {record.record_id}, 总费用: {record.total_fee:.2f}元",
            deduction_impact=0.0,
            confidence=100.0,
            suggested_action="请核对结算记录信息"
        )

        # 执行规则引擎，获取命中结果
        deduction_results = self.engine.execute(record)

        # 构建因果图
        graph = CausalGraph(root_node=root_node, nodes=[root_node])
        graph.trace_date = record.settlement_date

        if not deduction_results:
            # 没有命中任何规则，添加一个"通过"节点
            leaf_node = CausalNode(
                node_id=self._generate_node_id(),
                node_type="LEAF",
                rule_id=None,
                rule_name="审核通过",
                condition_result=True,
                hit_reason="未命中任何规则，审核通过",
                deduction_impact=0.0,
                confidence=100.0,
                suggested_action="无需处理"
            )
            leaf_node.parent_nodes = [root_node.node_id]
            root_node.child_nodes.append(leaf_node.node_id)
            graph.add_node(leaf_node)
            return graph

        # 按优先级排序（高优先级在前）
        sorted_results = sorted(
            deduction_results,
            key=lambda x: self._get_rule_priority(x.rule_id),
            reverse=True
        )

        # 构建因果链
        prev_node = root_node
        total_deduction = 0.0

        for i, result in enumerate(sorted_results):
            is_last = (i == len(sorted_results) - 1)

            # 计算影响金额
            deduction_impact = result.deduction_amount
            total_deduction += deduction_impact

            # 计算置信度
            confidence = self._calculate_confidence(result, record)

            # 节点类型
            node_type = "LEAF" if is_last else "INTERMEDIATE"

            # 创建因果节点
            node = CausalNode(
                node_id=self._generate_node_id(),
                node_type=node_type,
                rule_id=result.rule_id,
                rule_name=result.rule_name,
                condition_result=True,
                hit_reason=result.hit_reason,
                deduction_impact=deduction_impact,
                confidence=confidence,
                suggested_action=result.suggested_action
            )

            # 建立父子关系
            node.parent_nodes = [prev_node.node_id]
            prev_node.child_nodes.append(node.node_id)

            # 记录到图中
            graph.add_node(node)
            prev_node = node

        # 更新总扣款金额
        graph.total_deduction = total_deduction

        return graph

    def _generate_node_id(self) -> str:
        """生成唯一节点ID"""
        self.node_counter += 1
        return f"node_{self.node_counter:03d}"

    def _get_rule_priority(self, rule_id: str) -> int:
        """获取规则优先级"""
        rule = self.engine.loader.get_rule_by_id(rule_id)
        return rule.priority if rule else 0

    def _calculate_confidence(self, result: DeductionResult, record: SettlementRecord) -> float:
        """计算因果链置信度"""
        base_confidence = 80.0

        # 规则优先级加成（优先级越高，置信度越高）
        priority = self._get_rule_priority(result.rule_id)
        priority_bonus = (priority - 5) * 2.0  # 5为中间值

        # 扣款金额越大，置信度越高（但有上限）
        fee_factor = min(result.deduction_amount / record.total_fee, 1.0) * 10.0

        confidence = base_confidence + priority_bonus + fee_factor
        return min(max(confidence, 0.0), 100.0)

    def export_to_dict(self, graph: CausalGraph) -> Dict[str, Any]:
        """导出为字典格式"""
        return {
            'root': graph.root_node.to_dict(),
            'nodes': [node.to_dict() for node in graph.nodes],
            'total_deduction': graph.total_deduction,
            'trace_date': graph.trace_date
        }

    def export_to_json(self, graph: CausalGraph) -> str:
        """导出为 JSON 字符串"""
        import json
        return json.dumps(self.export_to_dict(graph), ensure_ascii=False, indent=2)

    def export_to_dot(self, graph: CausalGraph) -> str:
        """导出为 DOT 格式（Graphviz 可用）"""
        lines = ["digraph causal_graph {", "  rankdir=TB;"]

        # 节点定义
        for node in graph.nodes:
            if node.node_type == "ROOT":
                shape = "box"
                color = "#3498db"
            elif node.node_type == "LEAF":
                shape = "ellipse"
                color = "#e74c3c" if node.deduction_impact > 0 else "#27ae60"
            else:
                shape = "diamond"
                color = "#f39c12"

            label = f"{node.rule_name}\\n({node.hit_reason[:30]}...)" if len(node.hit_reason) > 30 else f"{node.rule_name}\\n({node.hit_reason})"
            lines.append(f'  {node.node_id} [label="{label}" shape={shape} color="{color}" style=filled];')

        # 边定义
        for node in graph.nodes:
            for child_id in node.child_nodes:
                lines.append(f"  {node.node_id} -> {child_id};")

        lines.append("}")
        return "\n".join(lines)

    def get_path_summary(self, graph: CausalGraph) -> str:
        """获取路径摘要"""
        lines = []
        lines.append(f"因果链共 {len(graph.nodes)} 个节点，总扣款 {graph.total_deduction:.2f} 元")

        for node in graph.nodes:
            if node.node_type != "ROOT":
                indent = "  " * (len(node.parent_nodes))
                lines.append(f"{indent}├── {node.rule_name}: {node.deduction_impact:.2f}元 (置信度: {node.confidence:.1f}%)")

        return "\n".join(lines)


class ActionSuggestionGenerator:
    """操作建议生成器"""

    def __init__(self):
        self.suggestion_templates: Dict[str, str] = {
            'drug_ratio': '建议降低药占比至{threshold}%，加强合理用药管理',
            'frequency': '建议评估药品使用频次，必要时调整用药方案',
            'contraindication': '建议补充适应症审批或更换替代药品',
            'diagnosis_mismatch': '建议核实诊断与操作/项目的匹配性',
            'high_cost': '建议提交详细费用说明及诊疗依据',
            'service_fee': '建议核实医疗服务项目的计费准确性',
            'reject': '请立即核查结算记录的真实性'
        }

    def generate(self, result: DeductionResult, rule: InsuranceRule) -> str:
        """根据规则类型生成建议"""
        category = rule.category if hasattr(rule, 'category') else ''

        if category in self.suggestion_templates:
            template = self.suggestion_templates[category]
            # 简单替换（实际可用更复杂的模板引擎）
            if '{threshold}' in template:
                # 从条件中提取阈值
                threshold = self._extract_threshold(rule.condition)
                return template.format(threshold=threshold)
            return template

        return rule.description if hasattr(rule, 'description') else '建议核查'

    def _extract_threshold(self, condition: str) -> str:
        """从条件表达式中提取阈值"""
        import re
        match = re.search(r'>([\d.]+)', condition)
        if match:
            return match.group(1)
        return "30"  # 默认值