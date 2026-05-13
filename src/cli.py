"""医保扣款因果追溯引擎 - CLI 工具"""

import sys
import click
from pathlib import Path
from typing import Optional
import rich
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.syntax import Syntax
from rich.prompt import Prompt, Confirm

from .config import DEFAULT_RULES_PATH, DATA_DIR
from .engine import RuleEngine
from .tracer import CausalTracer, ActionSuggestionGenerator
from .models import SettlementRecord, AuditResult

console = Console()


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """医保扣款因果追溯引擎

    输入医保结算结果（被扣/被拒的结算记录），反向追溯并可视化
    「哪条审核规则导致了这笔钱被扣」，输出按规则命中的因果链路图。

    对口医保办、医务处。
    """
    pass


@cli.command()
@click.argument("csv_file", type=click.Path(exists=True))
@click.option("--rules", "-r", default=DEFAULT_RULES_PATH, help="规则 YAML 文件路径")
@click.option("--dry-run", is_flag=True, help="仅模拟导入，不保存到数据库")
def import_data(csv_file: str, rules: str, dry_run: bool):
    """导入结算 CSV 数据

    从 CSV 文件导入结算记录，并使用指定规则进行预检。
    """
    from .storage import init_db, save_settlement, get_settlement_count

    console.print(f"[bold blue]导入结算数据:[/bold blue] {csv_file}")
    console.print(f"[bold blue]规则文件:[/bold blue] {rules}")

    # 初始化数据库
    if not dry_run:
        init_db()

    # 加载规则
    try:
        engine = RuleEngine(rules)
        engine.prepare()
    except Exception as e:
        console.print(f"[bold red]加载规则失败:[/bold red] {e}")
        sys.exit(1)

    # 读取 CSV
    import csv
    records = []
    skipped = 0

    with open(csv_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                record = SettlementRecord.from_csv_row(row)
                records.append(record)
            except Exception as e:
                skipped += 1
                continue

    console.print(f"[green]成功读取 {len(records)} 条记录[/green]")
    if skipped > 0:
        console.print(f"[yellow]跳过 {skipped} 条无效记录[/yellow]")

    # 预检
    pass_count = 0
    deduct_count = 0
    reject_count = 0

    for record in records:
        results = engine.execute(record)
        if not results:
            pass_count += 1
        else:
            for r in results:
                if r.deduction_type == "REJECT":
                    reject_count += 1
                    break
                else:
                    deduct_count += 1
                    break

    # 保存到数据库
    if not dry_run:
        for record in records:
            try:
                save_settlement(record)
            except Exception:
                pass

        total = get_settlement_count()
        console.print(f"[green]已保存到数据库，当前共 {total} 条记录[/green]")

    # 显示预检统计
    table = Table(title="预检结果统计")
    table.add_column("状态", style="cyan")
    table.add_column("数量", style="magenta")
    table.add_column("说明", style="dim")

    table.add_row("通过", str(pass_count), "未命中规则")
    table.add_row("扣款", str(deduct_count), "部分扣款")
    table.add_row("拒付", str(reject_count), "全额拒付")
    table.add_row("[bold]总计[/bold]", str(len(records)), "")

    console.print(table)


@cli.command()
@click.option("--rules", "-r", default=None, help="指定规则文件路径")
@click.option("--list", "list_rules", is_flag=True, help="列出所有已加载规则")
@click.option("--category", "-c", default=None, help="按分类筛选规则")
def rules(rules: Optional[str], list_rules: bool, category: Optional[str]):
    """查看或导入规则"""
    from .storage import save_rule, get_rule_count

    rules_path = rules or DEFAULT_RULES_PATH

    # 加载规则
    try:
        engine = RuleEngine(rules_path)
        engine.prepare()
    except Exception as e:
        console.print(f"[bold red]加载规则失败:[/bold red] {e}")
        sys.exit(1)

    all_rules = engine.loader.get_rules()

    if list_rules:
        console.print(f"[bold blue]共加载 {len(all_rules)} 条规则[/bold blue]")

        table = Table(title="规则列表")
        table.add_column("ID", style="cyan")
        table.add_column("名称", style="green")
        table.add_column("优先级", style="yellow")
        table.add_column("类型", style="magenta")
        table.add_column("分类", style="dim")

        for rule in sorted(all_rules, key=lambda r: r.priority, reverse=True):
            if category and rule.category != category:
                continue
            table.add_row(
                rule.id,
                rule.name,
                str(rule.priority),
                rule.deduction_type,
                rule.category or "-"
            )

        console.print(table)
    else:
        console.print(f"[bold green]规则加载成功，共 {len(all_rules)} 条规则[/bold green]")


@cli.command()
@click.argument("record_id", required=False)
@click.option("--rules", "-r", default=DEFAULT_RULES_PATH, help="规则文件路径")
@click.option("--all", "trace_all", is_flag=True, help="追溯所有扣款记录")
@click.option("--limit", "-n", default=10, help="最多追溯记录数")
@click.option("--output", "-o", type=click.Path(), help="输出文件路径")
@click.option("--format", "-f", type=click.Choice(["text", "json", "dot"]), default="text", help="输出格式")
@click.option("--debug", is_flag=True, help="调试模式，显示详细规则匹配过程")
def trace(record_id: Optional[str], rules: str, trace_all: bool, limit: int, output: Optional[str], format: str, debug: bool):
    """追溯结算记录的扣款原因

    根据结算记录 ID 追溯其扣款原因，输出因果链路图。

    如不指定 record_id 且未使用 --all，则进入交互式选择模式。
    """
    from .storage import get_settlements_by_result, get_settlement_by_id

    # 加载规则
    try:
        engine = RuleEngine(rules)
        engine.prepare()
    except Exception as e:
        console.print(f"[bold red]加载规则失败:[/bold red] {e}")
        sys.exit(1)

    tracer = CausalTracer(engine)

    # 获取要追溯的记录
    records = []

    if trace_all:
        # 获取所有 DEDUCT/REJECT 记录
        settlements = get_settlements_by_result(["DEDUCT", "REJECT"])
        records = [s for s in settlements[:limit]]
        if not records:
            console.print("[yellow]未找到需要追溯的扣款/拒付记录[/yellow]")
            sys.exit(0)
        console.print(f"[bold blue]追溯最近 {len(records)} 条扣款记录[/bold blue]")
    elif record_id:
        record = get_settlement_by_id(record_id)
        if not record:
            console.print(f"[bold red]未找到记录: {record_id}[/bold red]")
            sys.exit(1)
        records = [record]
    else:
        # 交互式选择
        console.print("[bold blue]请选择要追溯的记录:[/bold blue]")
        settlements = get_settlements_by_result(["DEDUCT", "REJECT"])
        if not settlements:
            console.print("[yellow]未找到需要追溯的扣款/拒付记录[/yellow]")
            sys.exit(0)

        for i, s in enumerate(settlements[:20]):
            console.print(f"  [{i+1}] {s.record_id} - {s.diagnosis_code} - {s.total_fee:.2f}元")
        console.print(f"  [0] 取消")

        choice = Prompt.ask("选择记录编号", default="0")
        try:
            idx = int(choice)
            if idx == 0:
                sys.exit(0)
            records = [settlements[idx - 1]]
        except ValueError:
            console.print("[bold red]无效选择[/bold red]")
            sys.exit(1)

    # 执行追溯
    results_text = []

    for record in records:
        console.print(f"\n[bold cyan]追溯记录:[/bold cyan] {record.record_id}")

        if debug:
            console.print(Panel("[bold]规则匹配过程详情[/bold]"))

            # 调试模式：显示每个规则的评估结果
            for rule in engine.loader.get_rules():
                func = engine.executor.compiled_funcs.get(rule.id)
                if not func:
                    continue

                try:
                    hit, reason = func(record)
                    status = "[green]命中[/green]" if hit else "[dim]未命中[/dim]"
                    console.print(f"  {rule.name}: {status}")
                    if hit:
                        console.print(f"    条件: {rule.condition}")
                except Exception as e:
                    console.print(f"  [red]{rule.name}: 错误 {e}[/red]")

            console.print()

        # 执行追溯
        graph = tracer.trace(record)

        if format == "text":
            # 文本输出
            text_output = tracer.get_path_summary(graph)
            results_text.append(text_output)
            console.print(Panel(text_output, title=f"因果链路 - {record.record_id}", expand=False))

            # 显示节点详情
            for node in graph.nodes:
                if node.node_type == "ROOT":
                    continue
                console.print(f"  [bold]{node.rule_name}[/bold]")
                console.print(f"    扣款影响: {node.deduction_impact:.2f} 元")
                console.print(f"    置信度: {node.confidence:.1f}%")
                console.print(f"    建议: {node.suggested_action}")

        elif format == "json":
            json_output = tracer.export_to_json(graph)
            results_text.append(json_output)
            syntax = Syntax(json_output, "json", theme="monokai", line_numbers=False)
            console.print(syntax)

        elif format == "dot":
            dot_output = tracer.export_to_dot(graph)
            results_text.append(dot_output)
            console.print(dot_output)

    # 保存到文件
    if output:
        output_path = Path(output)
        if format == "text":
            output_path.write_text("\n\n".join(results_text), encoding="utf-8")
        elif format == "json":
            output_path.write_text(results_text[0] if results_text else "[]", encoding="utf-8")
        elif format == "dot":
            output_path.write_text("\n\n".join(results_text), encoding="utf-8")
        console.print(f"[green]已保存到: {output}[/green]")


@cli.command()
@click.option("--record-id", "-r", required=True, help="结算记录 ID")
@click.option("--output", "-o", default="causal_report.html", help="输出文件路径")
@click.option("--rules", "-r", default=DEFAULT_RULES_PATH, help="规则文件路径")
def export(record_id: str, output: str, rules: str):
    """导出 HTML 报告

    为指定结算记录生成可视化的因果链路 HTML 报告。
    """
    from .storage import get_settlement_by_id
    from .report import ReportGenerator

    # 获取记录
    record = get_settlement_by_id(record_id)
    if not record:
        console.print(f"[bold red]未找到记录: {record_id}[/bold red]")
        sys.exit(1)

    # 加载规则
    try:
        engine = RuleEngine(rules)
        engine.prepare()
    except Exception as e:
        console.print(f"[bold red]加载规则失败:[/bold red] {e}")
        sys.exit(1)

    # 追溯
    tracer = CausalTracer(engine)
    graph = tracer.trace(record)

    # 生成报告
    try:
        generator = ReportGenerator()
        html_path = generator.generate_report(record, graph, output)
        console.print(f"[bold green]报告已生成:[/bold green] {html_path}")
    except Exception as e:
        console.print(f"[bold red]生成报告失败:[/bold red] {e}")
        sys.exit(1)


@cli.command()
@click.option("--result", "-r", type=click.Choice(["PASS", "DEDUCT", "REJECT", "ALL"]), default="ALL")
@click.option("--limit", "-n", default=50, help="最多显示记录数")
def list_records(result: str, limit: int):
    """列出已导入的结算记录"""
    from .storage import get_all_settlements

    filter_results = None if result == "ALL" else [result]

    settlements = get_all_settlements(filter_results, limit)

    if not settlements:
        console.print("[yellow]未找到结算记录[/yellow]")
        console.print("[dim]提示：先使用 import 命令导入数据[/dim]")
        sys.exit(0)

    console.print(f"[bold blue]共找到 {len(settlements)} 条记录[/bold blue]")

    table = Table(title="结算记录列表")
    table.add_column("记录ID", style="cyan")
    table.add_column("诊断", style="green")
    table.add_column("总费用", style="yellow", justify="right")
    table.add_column("扣款", style="red", justify="right")
    table.add_column("审核结果", style="magenta")
    table.add_column("结算日期", style="dim")

    for s in settlements:
        result_style = {
            "PASS": "green",
            "DEDUCT": "yellow",
            "REJECT": "red"
        }.get(s.audit_result.value, "white")

        table.add_row(
            s.record_id,
            s.diagnosis_code,
            f"{s.total_fee:.2f}",
            f"{s.deduction_amount:.2f}",
            f"[{result_style}]{s.audit_result.value}[/{result_style}]",
            s.settlement_date
        )

    console.print(table)


@cli.command()
@click.option("--days", "-d", default=30, help="统计天数")
def stats(days: int):
    """显示扣款统计信息"""
    from .storage import get_deduction_stats

    stats_data = get_deduction_stats(days)

    console.print(Panel(f"[bold]最近 {days} 天扣款统计[/bold]"))

    table = Table()
    table.add_column("指标", style="cyan")
    table.add_column("值", style="magenta", justify="right")

    table.add_row("总扣款金额", f"{stats_data.get('total_deduction', 0):.2f} 元")
    table.add_row("总记录数", str(stats_data.get('total_records', 0)))
    table.add_row("平均扣款", f"{stats_data.get('avg_deduction', 0):.2f} 元")
    table.add_row("扣款记录数", str(stats_data.get('deduct_count', 0)))
    table.add_row("拒付记录数", str(stats_data.get('reject_count', 0)))

    console.print(table)

    # TOP 规则
    top_rules = stats_data.get('top_rules', [])
    if top_rules:
        console.print("\n[bold cyan]TOP 扣款原因:[/bold cyan]")
        for i, (rule_id, count, amount) in enumerate(top_rules[:5], 1):
            console.print(f"  {i}. {rule_id} - {count} 次 - {amount:.2f} 元")


@cli.command()
@click.option("--start", "-s", required=True, help="开始日期 (YYYY-MM-DD)")
@click.option("--end", "-e", required=True, help="结束日期 (YYYY-MM-DD)")
@click.option("--result", "-r", type=click.Choice(["PASS", "DEDUCT", "REJECT", "ALL"]), default="ALL")
@click.option("--limit", "-n", default=100, help="最多显示记录数")
def query(start: str, end: str, result: str, limit: int):
    """按日期范围查询结算记录

    使用 --start 和 --end 指定日期范围，格式为 YYYY-MM-DD。
    """
    from .storage import get_settlements_by_date_range

    filter_results = None if result == "ALL" else [result]

    settlements = get_settlements_by_date_range(start, end, filter_results, limit)

    if not settlements:
        console.print("[yellow]未找到符合条件的结算记录[/yellow]")
        sys.exit(0)

    console.print(f"[bold blue]日期范围 {start} 至 {end}，共找到 {len(settlements)} 条记录[/bold blue]")

    table = Table(title=f"结算记录 - {start} 至 {end}")
    table.add_column("记录ID", style="cyan")
    table.add_column("科室", style="blue")
    table.add_column("诊断", style="green")
    table.add_column("总费用", style="yellow", justify="right")
    table.add_column("扣款", style="red", justify="right")
    table.add_column("审核结果", style="magenta")
    table.add_column("结算日期", style="dim")

    for s in settlements:
        result_style = {
            "PASS": "green",
            "DEDUCT": "yellow",
            "REJECT": "red"
        }.get(s.audit_result.value, "white")

        table.add_row(
            s.record_id,
            getattr(s, 'department', 'N/A')[:10] if hasattr(s, 'department') else 'N/A',
            s.diagnosis_code,
            f"{s.total_fee:.2f}",
            f"{s.deduction_amount:.2f}",
            f"[{result_style}]{s.audit_result.value}[/{result_style}]",
            s.settlement_date
        )

    console.print(table)

    # 统计小计
    total_deduction = sum(s.deduction_amount for s in settlements)
    total_fee = sum(s.total_fee for s in settlements)
    console.print(f"\n[bold]小计:[/bold] 总扣款 {total_deduction:.2f} 元 / 总费用 {total_fee:.2f} 元")


@cli.command()
@click.option("--days", "-d", default=30, help="统计天数")
@click.option("--start", "-s", help="开始日期 (YYYY-MM-DD)，优先级高于 --days")
@click.option("--end", "-e", help="结束日期 (YYYY-MM-DD)，优先级高于 --days")
def dept_stats(days: int, start: Optional[str], end: Optional[str]):
    """按科室聚合显示扣款统计

    显示各科室的扣款金额、扣款次数、平均扣款等统计信息。
    """
    from datetime import datetime, timedelta
    from .storage import get_department_stats

    # 计算日期范围
    if start and end:
        start_date = start
        end_date = end
    else:
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    dept_data = get_department_stats(start_date, end_date)

    if not dept_data:
        console.print("[yellow]未找到符合条件的统计数据[/yellow]")
        sys.exit(0)

    console.print(f"[bold blue]科室扣款统计 ({start_date} 至 {end_date})[/bold blue]")

    table = Table(title="科室扣款统计")
    table.add_column("科室", style="cyan")
    table.add_column("总记录", style="white", justify="right")
    table.add_column("扣款总额", style="red", justify="right")
    table.add_column("平均扣款", style="yellow", justify="right")
    table.add_column("扣款次数", style="magenta", justify="right")
    table.add_column("拒付次数", style="red", justify="right")
    table.add_column("通过次数", style="green", justify="right")

    for dept in dept_data:
        table.add_row(
            dept['department'][:12],
            str(dept['total_count']),
            f"{dept['total_deduction']:.2f}",
            f"{dept['avg_deduction']:.2f}",
            str(dept['deduct_count']),
            str(dept['reject_count']),
            str(dept['pass_count'])
        )

    console.print(table)

    # 总体统计
    total_deduction = sum(d['total_deduction'] for d in dept_data)
    total_count = sum(d['total_count'] for d in dept_data)
    console.print(f"\n[bold]合计:[/bold] {total_count} 条记录，总扣款 {total_deduction:.2f} 元")


def main():
    """CLI 主入口"""
    cli()


if __name__ == "__main__":
    main()
