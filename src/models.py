"""核心数据模型 - Core Data Models"""

from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class AuditResult(Enum):
    """审核结果枚举"""
    PASS = "PASS"
    DEDUCT = "DEDUCT"
    REJECT = "REJECT"

    @classmethod
    def from_str(cls, value: str) -> "AuditResult":
        """从字符串转换为枚举"""
        value = value.upper().strip()
        for item in cls:
            if item.value == value:
                return item
        raise ValueError(f"Invalid audit result: {value}")


@dataclass
class SettlementRecord:
    """结算记录数据模型"""
    record_id: str
    patient_id: str
    hospital_code: str
    department: str = ""
    diagnosis_code: str = ""
    surgery_code: Optional[str] = None
    total_fee: float = 0.0
    drug_fee: float = 0.0
    material_fee: float = 0.0
    service_fee: float = 0.0
    settlement_date: str = ""
    audit_result: AuditResult = AuditResult.PASS
    deduction_amount: float = 0.0
    rejection_reason: Optional[str] = None

    def __post_init__(self):
        """数据类型验证"""
        if isinstance(self.audit_result, str):
            self.audit_result = AuditResult.from_str(self.audit_result)

        # 费用字段验证
        for fee_field in ['total_fee', 'drug_fee', 'material_fee', 'service_fee', 'deduction_amount']:
            value = getattr(self, fee_field)
            if value < 0:
                raise ValueError(f"{fee_field} must be non-negative, got {value}")

    @property
    def drug_ratio(self) -> float:
        """药占比计算"""
        if self.total_fee <= 0:
            return 0.0
        return self.drug_fee / self.total_fee

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        result = asdict(self)
        result['audit_result'] = self.audit_result.value
        return result

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SettlementRecord":
        """从字典创建"""
        # 处理枚举类型
        if 'audit_result' in data and isinstance(data['audit_result'], str):
            data = data.copy()
            data['audit_result'] = AuditResult.from_str(data['audit_result'])
        return cls(**data)

    @classmethod
    def from_csv_row(cls, row: Dict[str, str]) -> "SettlementRecord":
        """从 CSV 行创建（处理字符串类型）"""
        def parse_float(value: str, default: float = 0.0) -> float:
            try:
                return float(value) if value.strip() else default
            except ValueError:
                return default

        record = cls(
            record_id=row.get('record_id', ''),
            patient_id=row.get('patient_id', ''),
            hospital_code=row.get('hospital_code', ''),
            department=row.get('department', ''),
            diagnosis_code=row.get('diagnosis_code', ''),
            surgery_code=row.get('surgery_code') or None,
            total_fee=parse_float(row.get('total_fee', '0')),
            drug_fee=parse_float(row.get('drug_fee', '0')),
            material_fee=parse_float(row.get('material_fee', '0')),
            service_fee=parse_float(row.get('service_fee', '0')),
            settlement_date=row.get('settlement_date', ''),
            audit_result=AuditResult.from_str(row.get('audit_result', 'PASS')),
            deduction_amount=parse_float(row.get('deduction_amount', '0')),
            rejection_reason=row.get('rejection_reason') or None
        )
        return record


@dataclass
class DeductionResult:
    """扣款结果数据模型"""
    record_id: str
    rule_id: str
    rule_name: str
    deduction_type: str  # PERCENTAGE, FIXED, REJECT
    deduction_amount: float
    deduction_ratio: float = 0.0  # 扣款比例
    hit_reason: str = ""  # 命中原因描述
    suggested_action: str = ""  # 建议操作

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return asdict(self)


@dataclass
class InsuranceRule:
    """医保规则数据模型"""
    id: str
    name: str
    condition: str  # 条件表达式
    priority: int = 5  # 优先级 1-10
    deduction_type: str = "FIXED"  # PERCENTAGE, FIXED, REJECT
    deduction_amount: float = 0.0
    deduction_ratio: float = 0.0  # 扣款比例（如 0.1 表示 10%）
    category: str = ""  # 规则分类：药占比、频次、超适应症等
    description: str = ""  # 规则描述
    enabled: bool = True

    def __post_init__(self):
        """数据类型验证"""
        if not 1 <= self.priority <= 10:
            raise ValueError(f"priority must be between 1 and 10, got {self.priority}")

        if self.deduction_type not in ['PERCENTAGE', 'FIXED', 'REJECT']:
            raise ValueError(f"Invalid deduction_type: {self.deduction_type}")

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "InsuranceRule":
        """从字典创建"""
        return cls(**data)


@dataclass
class CausalLink:
    """因果链路节点数据模型"""
    node_id: str
    node_type: str  # ROOT, INTERMEDIATE, LEAF
    rule_id: Optional[str] = None
    rule_name: str = ""
    condition_result: bool = False  # 条件是否满足
    hit_reason: str = ""  # 命中原因
    deduction_impact: float = 0.0  # 影响金额
    confidence: float = 80.0  # 置信度 0-100
    suggested_action: str = ""  # 建议操作
    parent_nodes: List[str] = field(default_factory=list)  # 父节点 ID 列表
    child_nodes: List[str] = field(default_factory=list)  # 子节点 ID 列表

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return asdict(self)


@dataclass
class CausalGraph:
    """因果图数据模型"""
    root_node: CausalLink  # 根节点（原始结算记录）
    nodes: List[CausalLink] = field(default_factory=list)  # 所有节点
    total_deduction: float = 0.0  # 总扣款金额
    trace_date: str = ""  # 追溯时间

    def add_node(self, node: CausalLink):
        """添加节点"""
        self.nodes.append(node)

    def get_node(self, node_id: str) -> Optional[CausalLink]:
        """根据 ID 获取节点"""
        for node in self.nodes:
            if node.node_id == node_id:
                return node
        return None

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            'root': self.root_node.to_dict(),
            'nodes': [n.to_dict() for n in self.nodes],
            'total_deduction': self.total_deduction,
            'trace_date': self.trace_date
        }

    def to_json(self) -> str:
        """导出为 JSON 字符串"""
        import json
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)