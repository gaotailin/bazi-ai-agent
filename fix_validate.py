"""
fix_validate.py
修复后规则校验脚本

用途：对 knowledge/core/ten_gods.md 中 K-ZG-010 至 K-ZG-041 共8条规则，
      使用修复后的字段内容（补全 source、规避禁用词、优化 modern_suggestion）
      调用 validate_bazi_rule_verbose() 进行校验，输出对比结果及修复总结。

执行方式：
    python E:\命理智能体\fix_validate.py
"""

import sys
sys.path.insert(0, r"E:\命理智能体")

from compliance_checker import validate_bazi_rule_verbose, 规则列表

# 规则列表现已集中维护于 compliance_checker.规则列表，此处直接复用
RULES_FIXED = 规则列表


def run_validation() -> None:
    """执行全部规则校验并输出结果及修复总结。"""
    passed_ids: list[str] = []
    failed_ids: list[str] = []

    # ── 逐条校验输出 ──────────────────────────────────────────────────
    print("=" * 72)
    print("  修复后规则校验报告")
    print("=" * 72)
    print(f"{'规则 ID':<14} {'结论':<8} 失败项")
    print("-" * 72)

    for rule in RULES_FIXED:
        report = validate_bazi_rule_verbose(rule)
        if report.passed:
            passed_ids.append(rule["id"])
            print(f"{rule['id']:<14} {'通过':<8}")
        else:
            failed_ids.append(rule["id"])
            for check_name, reason in report.errors:
                print(f"{rule['id']:<14} {'需优化':<8} [{check_name}] {reason}")

    # ── 修复后校验总结 ────────────────────────────────────────────────
    total = len(RULES_FIXED)
    print()
    print("=" * 72)
    print("  修复后校验总结")
    print("=" * 72)
    print(f"  总规则数   : {total}")
    print(f"  通过       : {len(passed_ids)}  {passed_ids}")
    print(f"  未通过     : {len(failed_ids)}  {failed_ids if failed_ids else '无'}")
    print()

    if not failed_ids:
        print("  ✅ 全部规则通过程序化校验。")
        print("  ⚠️  注意：仍须人工持实体书核查典籍原文，方可将状态更新为 APPROVED。")
    else:
        print("  ❌ 以下规则仍需修复，请对照上方失败项处理：")
        for rid in failed_ids:
            print(f"     - {rid}")
        print()
        print("  修复后请重新执行本脚本确认。")

    print("=" * 72)
    print("  所有规则当前状态：🔄 PENDING（待人工审核）")
    print("  合规基准文件    ：ETHICS.md | agent_settings.yml")
    print("=" * 72)


if __name__ == "__main__":
    run_validation()
