"""最小调用示例（示意输出，非正式案例结果）。

本脚本使用**合成示例数据**演示 Skill 的完整调用流程：
    读入 → 盘点 → 清洗账本 → 组比较 → 绘图 → result.json → run.log → 覆盖率自检

运行：
    python examples/minimal_example.py [输出目录]
默认输出到当前工作目录下的 example_output/（可删）。
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import datasteps as ds

# --- 1) 示例输入（合成数据；正式案例请替换为 /input/ 下的真实文件） ----------
CSV = """group,metric,note
A,10.2,ok
A,11.1,ok
A,9.8,ok
A,10.2,dup
B,15.4,ok
B,14.9,ok
B,,missing
C,20.1,ok
C,21.3,ok
C,19.7,ok
"""


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    data_path = os.path.join(outdir, "example_input.csv")
    with open(data_path, "w", encoding="utf-8") as f:
        f.write(CSV)

    # --- 2) 导入与盘点 -------------------------------------------------------
    df, meta = ds.read_table(data_path)
    inv = ds.inventory(df)

    # --- 3) 清洗（账本记录规则与行数/索引影响） ------------------------------
    led = ds.CleanLedger(df.copy())
    led.coerce_numeric(["metric"], reason="metric 应为数值")
    led.drop_duplicates(subset=["group", "metric"], keep="first", reason="同组重复读数保留首条")
    led.dropna(subset=["group", "metric"], reason="组别或指标缺失的行剔除")
    clean = led.df

    # --- 4) 统计分析（自动做前提检验并选方法） ------------------------------
    stats = ds.compare_groups(clean, group="group", value="metric")

    # --- 5) 可视化 -----------------------------------------------------------
    fig_path = os.path.join(outdir, "figures", "metric_by_group.png")
    ds.plot_group_comparison(clean, "group", "metric", fig_path)

    # --- 6) result.json（示意输出，字段按真实 case.json 的 output_contract 回填） ---
    result = ds.write_result_json(
        os.path.join(outdir, "result.json"),
        case_id="EXAMPLE-synthetic-minimal",
        status="success",
        main_results={
            "note": "示意输出：合成数据，非正式案例结果",
            "clean_rows": len(clean),
            "group_comparison": stats,
            "figures": [fig_path],
        },
        evidence={
            "files_used": [data_path],
            "scripts": ["scripts/datasteps.py"],
            "log": "run.log",
            "steps": led.log,
            "note": "示意输出",
        },
        quality_checks={
            "inventory": inv,
            "ledger_summary": led.summary(),
            "assumptions": stats["assumptions"],
        },
        uncertainty={"items": ["合成数据仅用于说明接口，无科学结论"]},
        changes=led.log,
        notes={"items": ["示例标注：本文件全部为示意输出"]},
        # 若真实 case.json 的 output_contract 要求附加字段，作为关键字参数传入：
        # summary="...", tables=[...],
    )

    # --- 7) 运行日志 ---------------------------------------------------------
    ds.write_run_log(
        os.path.join(outdir, "run.log"),
        commands=["python examples/minimal_example.py"],
        extra={"case_id": result["case_id"], "status": result["status"],
               "n_rows_clean": len(clean)},
    )

    # --- 8) 输出契约覆盖率自检（真实案例用 load_case 读取 case.json） --------
    demo_case = {"output_contract": ["main_results", "evidence", "quality_checks",
                                     "uncertainty", "changes", "notes"]}
    cov = ds.check_result_coverage(result, demo_case)
    print(json.dumps({"output_dir": outdir, "main_method": stats["method"],
                      "p_value": stats["p_value"], "coverage": cov},
                     ensure_ascii=False, indent=2))
    return 0 if cov["complete"] else 1


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.getcwd(), "example_output")
    raise SystemExit(main(target))
