"""HTML 报告生成器 - HTML Report Generator"""

from pathlib import Path
from typing import Optional
import json

from .config import TEMPLATES_DIR, REPORTS_DIR
from .models import SettlementRecord, CausalGraph
from .tracer import CausalNode


class ReportGenerator:
    """HTML 报告生成器"""

    def __init__(self, template_name: str = "causal_report.html"):
        self.template_path = TEMPLATES_DIR / template_name

    def generate_report(
        self,
        record: SettlementRecord,
        graph: CausalGraph,
        output_path: str = "causal_report.html"
    ) -> str:
        """生成 HTML 报告"""
        # 确保输出目录存在
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

        output_file = Path(output_path)
        if output_file.is_absolute():
            final_path = output_file
        else:
            final_path = REPORTS_DIR / output_file

        # 准备数据
        report_data = self._prepare_report_data(record, graph)

        # 如果有自定义模板，使用模板渲染
        if self.template_path.exists():
            html_content = self._render_with_template(report_data)
        else:
            # 否则生成独立的 HTML
            html_content = self._generate_standalone_html(report_data)

        # 写入文件
        final_path.write_text(html_content, encoding="utf-8")

        return str(final_path)

    def _prepare_report_data(self, record: SettlementRecord, graph: CausalGraph) -> dict:
        """准备报告数据"""
        # 转换节点为字典
        nodes_data = []
        for node in graph.nodes:
            nodes_data.append({
                'node_id': node.node_id,
                'node_type': node.node_type,
                'rule_id': node.rule_id or '',
                'rule_name': node.rule_name,
                'condition_result': node.condition_result,
                'hit_reason': node.hit_reason,
                'deduction_impact': node.deduction_impact,
                'confidence': node.confidence,
                'suggested_action': node.suggested_action,
                'parent_nodes': node.parent_nodes,
                'child_nodes': node.child_nodes,
                'node_color': self._get_node_color(node)
            })

        # 构建树形结构
        tree = self._build_tree(graph.root_node if graph.nodes else None, nodes_data)

        # 生成 SVG 节点数据（用于模板）
        svg_nodes = self._generate_svg_nodes(nodes_data)

        return {
            'record': record,  # 直接传递对象，模板使用属性访问
            'graph': graph,    # 直接传递对象，模板使用属性访问
            'nodes': nodes_data,  # 兼容：列表形式的节点数据
            'svg_nodes': svg_nodes,  # SVG 布局数据
            'tree': tree,
            'summary': {
                'total_nodes': len(nodes_data),
                'root_cause': nodes_data[-1]['rule_name'] if len(nodes_data) > 1 else 'N/A',
                'confidence': nodes_data[-1]['confidence'] if len(nodes_data) > 1 else 100
            }
        }

    def _get_node_color(self, node) -> str:
        """获取节点颜色"""
        if node.node_type == 'ROOT':
            return '#3498db'
        elif node.node_type == 'INTERMEDIATE':
            return '#f39c12'
        elif node.node_type == 'LEAF':
            return '#e74c3c' if node.deduction_impact > 0 else '#27ae60'
        return '#3498db'

    def _generate_svg_nodes(self, nodes_data: list) -> list:
        """生成 SVG 布局数据"""
        if not nodes_data:
            return []

        # 按层级分组
        levels = {}
        for node in nodes_data:
            if node['node_type'] == 'ROOT':
                level = 0
            else:
                level = len(node['parent_nodes']) + 1
            if level not in levels:
                levels[level] = []
            levels[level].append(node)

        svg_nodes = []
        y_step = 90
        x_start = 100
        x_step = 200

        node_positions = {}

        for level, level_nodes in sorted(levels.items()):
            y = 50 + level * y_step
            for i, node in enumerate(level_nodes):
                # 计算 x 位置，使节点居中
                num_level_nodes = len(level_nodes)
                total_width = num_level_nodes * x_step
                x = x_start + i * x_step + (900 - total_width) / 2

                node_id = node['node_id']
                node_positions[node_id] = (x, y)

                svg_node = {
                    'node_id': node_id,
                    'rule_name': node['rule_name'],
                    'deduction_impact': node['deduction_impact'],
                    'confidence': node['confidence'],
                    'x': x,
                    'y': y,
                    'color': node.get('node_color', '#3498db'),
                    'parent_id': None,
                    'parent_x': None,
                    'parent_y': None
                }

                # 设置父节点位置
                parent_ids = node.get('parent_nodes', [])
                if parent_ids:
                    parent_id = parent_ids[0]  # 只取第一个父节点
                    if parent_id in node_positions:
                        parent_x, parent_y = node_positions[parent_id]
                        svg_node['parent_id'] = parent_id
                        svg_node['parent_x'] = parent_x
                        svg_node['parent_y'] = parent_y

                svg_nodes.append(svg_node)

        return svg_nodes

    def _build_tree(self, root, nodes_data: list) -> dict:
        """构建树形结构用于前端渲染"""
        if not root:
            return {}

        node_map = {n['node_id']: n for n in nodes_data}

        def build_subtree(node_id: str) -> dict:
            node = node_map.get(node_id, {})
            return {
                'id': node.get('node_id', ''),
                'name': node.get('rule_name', ''),
                'type': node.get('node_type', ''),
                'impact': node.get('deduction_impact', 0),
                'confidence': node.get('confidence', 0),
                'reason': node.get('hit_reason', ''),
                'action': node.get('suggested_action', ''),
                'children': [build_subtree(cid) for cid in node.get('child_nodes', [])]
            }

        return build_subtree(root.node_id if hasattr(root, 'node_id') else 'root')

    def _render_with_template(self, data: dict) -> str:
        """使用 Jinja2 模板渲染"""
        try:
            from jinja2 import Environment, FileSystemLoader, select_autoescape

            env = Environment(
                loader=FileSystemLoader(str(TEMPLATES_DIR)),
                autoescape=select_autoescape(['html', 'xml'])
            )

            template = env.get_template('causal_report.html')
            return template.render(**data)
        except ImportError:
            # Jinja2 未安装，使用独立 HTML
            return self._generate_standalone_html(data)

    def _generate_standalone_html(self, data: dict) -> str:
        """生成独立的 HTML 报告"""
        record = data['record']
        graph = data['graph']
        summary = data['summary']

        # 计算颜色
        audit_color = {
            'PASS': '#27ae60',
            'DEDUCT': '#f39c12',
            'REJECT': '#e74c3c'
        }.get(record['audit_result'], '#95a5a6')

        audit_text = {
            'PASS': '通过',
            'DEDUCT': '部分扣款',
            'REJECT': '全额拒付'
        }.get(record['audit_result'], '未知')

        # 生成节点列表 HTML
        nodes_html = ""
        for i, node in enumerate(graph['nodes']):
            if node['node_type'] == 'ROOT':
                continue

            node_color = {
                'INTERMEDIATE': '#f39c12',
                'LEAF': '#e74c3c' if node['deduction_impact'] > 0 else '#27ae60'
            }.get(node['node_type'], '#3498db')

            nodes_html += f"""
            <div class="node-item" style="border-left: 4px solid {node_color};">
                <div class="node-header">
                    <span class="node-name">{node['rule_name']}</span>
                    <span class="node-confidence">{node['confidence']:.1f}%</span>
                </div>
                <div class="node-body">
                    <p class="node-reason">{node['hit_reason']}</p>
                    <p class="node-impact">扣款影响: <strong>{node['deduction_impact']:.2f} 元</strong></p>
                    <p class="node-action">{node['suggested_action']}</p>
                </div>
            </div>
            """

        # 生成 SVG 因果图
        svg_html = self._generate_svg_graph(graph['nodes'])

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>医保扣款因果追溯报告 - {record['record_id']}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; background: #f5f6fa; color: #2c3e50; line-height: 1.6; }}
        .container {{ max-width: 1200px; margin: 0 auto; padding: 20px; }}
        .header {{ background: linear-gradient(135deg, #3498db, #2980b9); color: white; padding: 30px; border-radius: 12px; margin-bottom: 20px; box-shadow: 0 4px 12px rgba(52, 152, 219, 0.3); }}
        .header h1 {{ font-size: 24px; margin-bottom: 10px; }}
        .header .subtitle {{ opacity: 0.9; font-size: 14px; }}
        .card {{ background: white; border-radius: 12px; padding: 20px; margin-bottom: 20px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); }}
        .card-title {{ font-size: 18px; font-weight: 600; color: #2c3e50; margin-bottom: 15px; border-bottom: 2px solid #3498db; padding-bottom: 10px; }}
        .info-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; }}
        .info-item {{ background: #f8f9fa; padding: 12px 15px; border-radius: 8px; }}
        .info-label {{ font-size: 12px; color: #7f8c8d; margin-bottom: 4px; text-transform: uppercase; }}
        .info-value {{ font-size: 16px; font-weight: 600; color: #2c3e50; }}
        .badge {{ display: inline-block; padding: 4px 12px; border-radius: 20px; font-size: 14px; font-weight: 600; color: white; }}
        .badge-pass {{ background: #27ae60; }}
        .badge-deduct {{ background: #f39c12; }}
        .badge-reject {{ background: #e74c3c; }}
        .graph-container {{ overflow-x: auto; padding: 20px; background: #f8f9fa; border-radius: 8px; }}
        .node-list {{ display: flex; flex-direction: column; gap: 15px; }}
        .node-item {{ background: #f8f9fa; padding: 15px; border-radius: 8px; transition: transform 0.2s; }}
        .node-item:hover {{ transform: translateX(4px); }}
        .node-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; }}
        .node-name {{ font-weight: 600; color: #2c3e50; font-size: 16px; }}
        .node-confidence {{ background: #3498db; color: white; padding: 2px 10px; border-radius: 10px; font-size: 12px; }}
        .node-body p {{ margin: 4px 0; font-size: 14px; color: #555; }}
        .node-impact strong {{ color: #e74c3c; }}
        .summary-stats {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 15px; }}
        .stat-item {{ text-align: center; padding: 15px; background: linear-gradient(135deg, #3498db, #2980b9); border-radius: 8px; color: white; }}
        .stat-value {{ font-size: 28px; font-weight: 700; }}
        .stat-label {{ font-size: 12px; opacity: 0.9; }}
        .action-section {{ background: #fff3cd; border: 1px solid #ffc107; border-radius: 8px; padding: 15px; }}
        .action-item {{ padding: 8px 0; border-bottom: 1px solid rgba(0,0,0,0.1); }}
        .action-item:last-child {{ border-bottom: none; }}
        .footer {{ text-align: center; color: #95a5a6; font-size: 12px; margin-top: 30px; padding-top: 20px; border-top: 1px solid #eee; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📋 医保扣款因果追溯报告</h1>
            <div class="subtitle">生成时间: {graph.get('trace_date', '')}</div>
        </div>

        <div class="card">
            <div class="card-title">📄 结算记录信息</div>
            <div class="info-grid">
                <div class="info-item">
                    <div class="info-label">记录ID</div>
                    <div class="info-value">{record['record_id']}</div>
                </div>
                <div class="info-item">
                    <div class="info-label">诊断编码</div>
                    <div class="info-value">{record['diagnosis_code']}</div>
                </div>
                <div class="info-item">
                    <div class="info-label">总费用</div>
                    <div class="info-value">{record['total_fee']:.2f} 元</div>
                </div>
                <div class="info-item">
                    <div class="info-label">药品费用</div>
                    <div class="info-value">{record['drug_fee']:.2f} 元 ({record['drug_ratio']:.1f}%)</div>
                </div>
                <div class="info-item">
                    <div class="info-label">扣款金额</div>
                    <div class="info-value" style="color: #e74c3c;">{record['deduction_amount']:.2f} 元</div>
                </div>
                <div class="info-item">
                    <div class="info-label">审核结果</div>
                    <div class="info-value">
                        <span class="badge badge-{record['audit_result'].lower()}">{audit_text}</span>
                    </div>
                </div>
            </div>
        </div>

        <div class="card">
            <div class="card-title">📊 追溯统计</div>
            <div class="summary-stats">
                <div class="stat-item">
                    <div class="stat-value">{graph['total_deduction']:.2f}</div>
                    <div class="stat-label">总扣款金额 (元)</div>
                </div>
                <div class="stat-item">
                    <div class="stat-value">{summary['total_nodes'] - 1}</div>
                    <div class="stat-label">命中规则数</div>
                </div>
                <div class="stat-item">
                    <div class="stat-value">{summary['confidence']:.1f}%</div>
                    <div class="stat-label">置信度</div>
                </div>
            </div>
        </div>

        <div class="card">
            <div class="card-title">🔗 因果链路图</div>
            <div class="graph-container">
                <svg viewBox="0 0 800 400" style="width: 100%; height: auto;">
                    {svg_html}
                </svg>
            </div>
        </div>

        <div class="card">
            <div class="card-title">📋 规则命中详情</div>
            <div class="node-list">
                {nodes_html}
            </div>
        </div>

        <div class="card">
            <div class="card-title">💡 整改建议</div>
            <div class="action-section">
                {self._generate_action_suggestions(graph['nodes'])}
            </div>
        </div>

        <div class="footer">
            <p>医保扣款因果追溯引擎 | Medical Insurance Causal Tracer v0.1.0</p>
            <p>本报告仅供参考，实际处理请遵循相关规定</p>
        </div>
    </div>
</body>
</html>"""

        return html

    def _generate_svg_graph(self, nodes: list) -> str:
        """生成 SVG 因果图"""
        if not nodes:
            return '<text x="400" y="200" text-anchor="middle">无数据</text>'

        # 简单层级布局
        levels = {}
        for node in nodes:
            level = 0 if node['node_type'] == 'ROOT' else (len(node['parent_nodes']) + 1)
            if level not in levels:
                levels[level] = []
            levels[level].append(node)

        svg_parts = []
        y_step = 80
        x_start = 100
        x_step = 200

        node_positions = {}

        for level, level_nodes in sorted(levels.items()):
            y = 50 + level * y_step
            for i, node in enumerate(level_nodes):
                x = x_start + i * x_step + (200 - len(level_nodes) * x_step) / 2
                node_id = node['node_id']

                # 节点颜色
                if node['node_type'] == 'ROOT':
                    color = '#3498db'
                elif node['node_type'] == 'LEAF':
                    color = '#e74c3c' if node['deduction_impact'] > 0 else '#27ae60'
                else:
                    color = '#f39c12'

                # 绘制节点
                svg_parts.append(f'''
                    <g transform="translate({x}, {y})">
                        <rect x="-80" y="-25" width="160" height="50" rx="8" fill="{color}" stroke="#2c3e50" stroke-width="2"/>
                        <text x="0" y="-5" text-anchor="middle" fill="white" font-size="12" font-weight="600">{node['rule_name'][:15]}</text>
                        <text x="0" y="12" text-anchor="middle" fill="white" font-size="10">{node['deduction_impact']:.0f}元</text>
                    </g>
                ''')

                node_positions[node_id] = (x, y)

                # 绘制连线
                for parent_id in node.get('parent_nodes', []):
                    if parent_id in node_positions:
                        px, py = node_positions[parent_id]
                        svg_parts.append(f'''
                            <line x1="{px}" y1="{py + 25}" x2="{x}" y2="{y - 25}" stroke="#7f8c8d" stroke-width="2"/>
                            <polygon points="{x},{y - 25} {x - 5},{y - 18} {x + 5},{y - 18}" fill="#7f8c8d"/>
                        ''')

        return '\n'.join(svg_parts)

    def _generate_action_suggestions(self, nodes: list) -> str:
        """生成整改建议 HTML"""
        suggestions = []
        for node in nodes:
            if node['node_type'] == 'ROOT' or not node.get('suggested_action'):
                continue

            if node.get('deduction_impact', 0) > 0:
                suggestions.append(f"""
                    <div class="action-item">
                        <strong>{node['rule_name']}</strong>: {node['suggested_action']}
                        <span style="color: #e74c3c;">（影响金额: {node['deduction_impact']:.2f} 元）</span>
                    </div>
                """)

        if not suggestions:
            return '<p>暂无整改建议</p>'

        return '\n'.join(suggestions)
