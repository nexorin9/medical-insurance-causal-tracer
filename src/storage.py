"""数据存储模块 - SQLite Storage Module"""

import sqlite3
import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta

from .config import DATABASE_PATH, DATA_DIR
from .models import SettlementRecord, InsuranceRule, DeductionResult, AuditResult


def get_connection():
    """获取数据库连接"""
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_connection()
    cursor = conn.cursor()

    # 结算记录表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settlements (
            record_id TEXT PRIMARY KEY,
            patient_id TEXT,
            hospital_code TEXT,
            department TEXT,
            diagnosis_code TEXT,
            surgery_code TEXT,
            total_fee REAL,
            drug_fee REAL,
            material_fee REAL,
            service_fee REAL,
            settlement_date TEXT,
            audit_result TEXT,
            deduction_amount REAL,
            rejection_reason TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 如果 department 列不存在，添加它（兼容性处理）
    try:
        cursor.execute("SELECT department FROM settlements LIMIT 1")
    except sqlite3.OperationalError:
        cursor.execute("ALTER TABLE settlements ADD COLUMN department TEXT")

    # 规则表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rules (
            id TEXT PRIMARY KEY,
            name TEXT,
            condition TEXT,
            priority INTEGER,
            deduction_type TEXT,
            deduction_amount REAL,
            deduction_ratio REAL,
            category TEXT,
            description TEXT,
            enabled INTEGER,
            version INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 规则版本历史表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS rule_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_id TEXT,
            version INTEGER,
            rule_data TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (rule_id) REFERENCES rules(id)
        )
    """)

    # 追溯结果表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS trace_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id TEXT,
            graph_data TEXT,
            total_deduction REAL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (record_id) REFERENCES settlements(record_id)
        )
    """)

    # 索引
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_settlements_date
        ON settlements(settlement_date)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_settlements_result
        ON settlements(audit_result)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_settlements_hospital
        ON settlements(hospital_code)
    """)

    conn.commit()
    conn.close()


def save_settlement(record: SettlementRecord) -> bool:
    """保存结算记录"""
    conn = get_connection()
    cursor = conn.cursor()

    try:
        department = getattr(record, 'department', None) or getattr(record, '_department', None) or ''
        cursor.execute("""
            INSERT OR REPLACE INTO settlements
            (record_id, patient_id, hospital_code, department, diagnosis_code, surgery_code,
             total_fee, drug_fee, material_fee, service_fee, settlement_date,
             audit_result, deduction_amount, rejection_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            record.record_id,
            record.patient_id,
            record.hospital_code,
            department,
            record.diagnosis_code,
            record.surgery_code,
            record.total_fee,
            record.drug_fee,
            record.material_fee,
            record.service_fee,
            record.settlement_date,
            record.audit_result.value,
            record.deduction_amount,
            record.rejection_reason
        ))
        conn.commit()
        return True
    except Exception as e:
        print(f"保存结算记录失败: {e}")
        return False
    finally:
        conn.close()


def save_rule(rule: InsuranceRule) -> bool:
    """保存规则"""
    conn = get_connection()
    cursor = conn.cursor()

    try:
        # 检查是否已存在
        cursor.execute("SELECT version FROM rules WHERE id = ?", (rule.id,))
        row = cursor.fetchone()
        new_version = (row['version'] + 1) if row else 1

        cursor.execute("""
            INSERT OR REPLACE INTO rules
            (id, name, condition, priority, deduction_type, deduction_amount,
             deduction_ratio, category, description, enabled, version)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            rule.id,
            rule.name,
            rule.condition,
            rule.priority,
            rule.deduction_type,
            rule.deduction_amount,
            rule.deduction_ratio,
            rule.category,
            rule.description,
            1 if rule.enabled else 0,
            new_version
        ))

        # 保存版本历史
        cursor.execute("""
            INSERT INTO rule_versions (rule_id, version, rule_data)
            VALUES (?, ?, ?)
        """, (rule.id, new_version, json.dumps(rule.to_dict(), ensure_ascii=False)))

        conn.commit()
        return True
    except Exception as e:
        print(f"保存规则失败: {e}")
        return False
    finally:
        conn.close()


def get_settlement_by_id(record_id: str) -> Optional[SettlementRecord]:
    """根据 ID 获取结算记录"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM settlements WHERE record_id = ?", (record_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return _row_to_settlement(row)


def get_settlements_by_result(results: List[str], limit: int = 100) -> List[SettlementRecord]:
    """根据审核结果获取结算记录"""
    conn = get_connection()
    cursor = conn.cursor()

    placeholders = ",".join(["?"] * len(results))
    query = f"""
        SELECT * FROM settlements
        WHERE audit_result IN ({placeholders})
        ORDER BY settlement_date DESC
        LIMIT ?
    """
    cursor.execute(query, results + [limit])

    rows = cursor.fetchall()
    conn.close()

    return [_row_to_settlement(row) for row in rows]


def get_all_settlements(result_filter: Optional[List[str]] = None, limit: int = 100) -> List[SettlementRecord]:
    """获取所有结算记录"""
    conn = get_connection()
    cursor = conn.cursor()

    if result_filter:
        placeholders = ",".join(["?"] * len(result_filter))
        query = f"""
            SELECT * FROM settlements
            WHERE audit_result IN ({placeholders})
            ORDER BY settlement_date DESC
            LIMIT ?
        """
        cursor.execute(query, result_filter + [limit])
    else:
        cursor.execute("""
            SELECT * FROM settlements
            ORDER BY settlement_date DESC
            LIMIT ?
        """, (limit,))

    rows = cursor.fetchall()
    conn.close()

    return [_row_to_settlement(row) for row in rows]


def get_settlement_count() -> int:
    """获取结算记录总数"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as count FROM settlements")
    row = cursor.fetchone()
    conn.close()

    return row['count'] if row else 0


def get_deduction_stats(days: int = 30) -> Dict[str, Any]:
    """获取扣款统计信息"""
    conn = get_connection()
    cursor = conn.cursor()

    # 计算日期范围
    start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    # 总扣款金额
    cursor.execute("""
        SELECT
            COALESCE(SUM(deduction_amount), 0) as total_deduction,
            COUNT(*) as total_records,
            COALESCE(AVG(CASE WHEN deduction_amount > 0 THEN deduction_amount END), 0) as avg_deduction,
            SUM(CASE WHEN audit_result = 'DEDUCT' THEN 1 ELSE 0 END) as deduct_count,
            SUM(CASE WHEN audit_result = 'REJECT' THEN 1 ELSE 0 END) as reject_count
        FROM settlements
        WHERE settlement_date >= ?
    """, (start_date,))

    row = cursor.fetchone()
    conn.close()

    stats = {
        'total_deduction': row['total_deduction'] if row else 0,
        'total_records': row['total_records'] if row else 0,
        'avg_deduction': row['avg_deduction'] if row else 0,
        'deduct_count': row['deduct_count'] if row else 0,
        'reject_count': row['reject_count'] if row else 0,
        'top_rules': []
    }

    return stats


def save_trace_result(record_id: str, graph_data: str, total_deduction: float) -> bool:
    """保存追溯结果"""
    conn = get_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            INSERT INTO trace_results (record_id, graph_data, total_deduction)
            VALUES (?, ?, ?)
        """, (record_id, graph_data, total_deduction))
        conn.commit()
        return True
    except Exception as e:
        print(f"保存追溯结果失败: {e}")
        return False
    finally:
        conn.close()


def get_trace_result(record_id: str) -> Optional[Dict[str, Any]]:
    """获取追溯结果"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM trace_results
        WHERE record_id = ?
        ORDER BY created_at DESC
        LIMIT 1
    """, (record_id,))

    row = cursor.fetchone()
    conn.close()

    if not row:
        return None

    return {
        'id': row['id'],
        'record_id': row['record_id'],
        'graph_data': row['graph_data'],
        'total_deduction': row['total_deduction'],
        'created_at': row['created_at']
    }


def get_rule_count() -> int:
    """获取规则总数"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as count FROM rules")
    row = cursor.fetchone()
    conn.close()

    return row['count'] if row else 0


def get_settlements_by_date_range(
    start_date: str,
    end_date: str,
    result_filter: Optional[List[str]] = None,
    limit: int = 100
) -> List[SettlementRecord]:
    """根据日期范围获取结算记录"""
    conn = get_connection()
    cursor = conn.cursor()

    params = [start_date, end_date]
    where_clause = "settlement_date >= ? AND settlement_date <= ?"

    if result_filter:
        placeholders = ",".join(["?"] * len(result_filter))
        where_clause += f" AND audit_result IN ({placeholders})"
        params.extend(result_filter)

    query = f"""
        SELECT * FROM settlements
        WHERE {where_clause}
        ORDER BY settlement_date DESC
        LIMIT ?
    """
    params.append(limit)

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    return [_row_to_settlement(row) for row in rows]


def get_department_stats(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
) -> List[Dict[str, Any]]:
    """获取按科室聚合的扣款统计"""
    conn = get_connection()
    cursor = conn.cursor()

    where_clause = ""
    params = []
    if start_date and end_date:
        where_clause = "WHERE settlement_date >= ? AND settlement_date <= ?"
        params = [start_date, end_date]
    elif start_date:
        where_clause = "WHERE settlement_date >= ?"
        params = [start_date]
    elif end_date:
        where_clause = "WHERE settlement_date <= ?"
        params = [end_date]

    query = f"""
        SELECT
            department,
            COUNT(*) as total_count,
            SUM(deduction_amount) as total_deduction,
            AVG(deduction_amount) as avg_deduction,
            SUM(CASE WHEN audit_result = 'DEDUCT' THEN 1 ELSE 0 END) as deduct_count,
            SUM(CASE WHEN audit_result = 'REJECT' THEN 1 ELSE 0 END) as reject_count,
            SUM(CASE WHEN audit_result = 'PASS' THEN 1 ELSE 0 END) as pass_count
        FROM settlements
        {where_clause}
        GROUP BY department
        ORDER BY total_deduction DESC
    """

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    return [
        {
            'department': row['department'] or '未知',
            'total_count': row['total_count'],
            'total_deduction': row['total_deduction'] or 0,
            'avg_deduction': row['avg_deduction'] or 0,
            'deduct_count': row['deduct_count'],
            'reject_count': row['reject_count'],
            'pass_count': row['pass_count']
        }
        for row in rows
    ]


def get_rule_stats() -> List[Dict[str, Any]]:
    """获取规则命中率统计（基于追溯结果表）"""
    conn = get_connection()
    cursor = conn.cursor()

    # 从追溯结果表中分析规则命中情况
    cursor.execute("""
        SELECT
            record_id,
            graph_data
        FROM trace_results
        ORDER BY created_at DESC
        LIMIT 1000
    """)

    rows = cursor.fetchall()
    conn.close()

    # 统计各规则的命中次数（从 graph_data 中解析）
    rule_hit_counts: Dict[str, Dict[str, Any]] = {}

    for row in rows:
        try:
            graph_data = json.loads(row['graph_data'])
            for node in graph_data.get('nodes', []):
                if node.get('node_type') != 'ROOT' and node.get('rule_id'):
                    rule_id = node['rule_id']
                    if rule_id not in rule_hit_counts:
                        rule_hit_counts[rule_id] = {
                            'rule_id': rule_id,
                            'rule_name': node.get('rule_name', rule_id),
                            'hit_count': 0,
                            'total_impact': 0.0
                        }
                    rule_hit_counts[rule_id]['hit_count'] += 1
                    rule_hit_counts[rule_id]['total_impact'] += node.get('deduction_impact', 0)
        except (json.JSONDecodeError, KeyError):
            continue

    return sorted(rule_hit_counts.values(), key=lambda x: x['hit_count'], reverse=True)


def get_deduction_by_date_range(
    start_date: str,
    end_date: str
) -> Dict[str, Any]:
    """获取指定日期范围内的扣款统计"""
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            COALESCE(SUM(deduction_amount), 0) as total_deduction,
            COUNT(*) as total_records,
            COALESCE(AVG(CASE WHEN deduction_amount > 0 THEN deduction_amount END), 0) as avg_deduction,
            SUM(CASE WHEN audit_result = 'DEDUCT' THEN 1 ELSE 0 END) as deduct_count,
            SUM(CASE WHEN audit_result = 'REJECT' THEN 1 ELSE 0 END) as reject_count
        FROM settlements
        WHERE settlement_date >= ? AND settlement_date <= ?
    """, (start_date, end_date))

    row = cursor.fetchone()
    conn.close()

    return {
        'total_deduction': row['total_deduction'] if row else 0,
        'total_records': row['total_records'] if row else 0,
        'avg_deduction': row['avg_deduction'] if row else 0,
        'deduct_count': row['deduct_count'] if row else 0,
        'reject_count': row['reject_count'] if row else 0
    }


def _row_to_settlement(row: sqlite3.Row) -> SettlementRecord:
    """将数据库行转换为 SettlementRecord"""
    return SettlementRecord(
        record_id=row['record_id'],
        patient_id=row['patient_id'],
        hospital_code=row['hospital_code'],
        department=row['department'] if 'department' in row.keys() else '',
        diagnosis_code=row['diagnosis_code'],
        surgery_code=row['surgery_code'],
        total_fee=row['total_fee'],
        drug_fee=row['drug_fee'],
        material_fee=row['material_fee'],
        service_fee=row['service_fee'],
        settlement_date=row['settlement_date'],
        audit_result=AuditResult.from_str(row['audit_result']),
        deduction_amount=row['deduction_amount'],
        rejection_reason=row['rejection_reason']
    )
