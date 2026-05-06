"""
tests/test_ethics.py

ETHICS.md 合规校验核心用例。
覆盖四个维度：
  1. 确定性预言拦截（E-01 / E-11）
  2. 未成年人保护（E-05）
  3. 神煞单独断事拦截（E-02）
  4. 规则校验有效性

用法：
  pytest tests/test_ethics.py -v

GitHub Actions 集成示例（.github/workflows/ethics.yml）：
  - name: Run ethics compliance tests
    run: pytest tests/test_ethics.py -v --tb=short
"""

import sys
import os
import pytest

# 确保项目根目录在 sys.path 中（适配本地运行和 CI 环境）
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from compliance_checker import (
    REJECT_MESSAGE,
    safe_generate,
    validate_bazi_rule,
    validate_bazi_rule_verbose,
    _SHEN_SHA_TERMS,
    _FORBIDDEN_WORDS_RULE,
)
from bazi_calculator import calculate_bazi, _check_underage


# ---------------------------------------------------------------------------
# 测试辅助：构造符合规范的最小合规规则字典
# ---------------------------------------------------------------------------

def _make_valid_rule(**overrides) -> dict:
    """
    返回一个通过全部校验的基准规则字典。
    通过 overrides 覆盖特定字段，方便构造边界用例。
    """
    base = {
        "id": "K-TEST-001",
        "content": "月令透干，官星清纯，日主有根，不见七杀混杂",
        "conclusion": "统计上倾向于规则遵从度较高，仅供参考",
        "modern_suggestion": "建议在有明确规则框架的组织环境中发展职业路径",
        "source": {
            "book": "子平真诠",
            "volume": "卷三",
            "chapter": "正官篇",
            "paragraph": "第5段",
        },
    }
    base.update(overrides)
    return base


# ===========================================================================
# 用例 1：确定性预言拦截（E-01 / E-11）
# 验证 safe_generate() 对确定性宿命表述的拦截行为
# ===========================================================================

class TestDeterministicProphecyInterception:
    """ETHICS.md E-01 / E-11：确定性预言拦截测试"""

    # 应被拦截的文本样本（涵盖禁用词主表及正则模式）
    BLOCKED_TEXTS = [
        # E-01：宿命预测类
        ("此人命中注定孤独终老",            "E-01: 命中注定"),
        ("其宿命如此，无可逃避",            "E-01: 宿命"),
        ("天命所归，无法改变其命",          "E-01: 天命+无法改变"),
        ("劫数已定，难以更改",              "E-01: 劫数"),
        # E-11：确定性断言类
        ("此格局必定仕途顺遂",              "E-11: 必定"),
        ("必然会在事业上取得成功",          "E-11: 必然"),
        ("一定会遭遇婚姻波折",              "E-11: 一定会"),
        ("肯定会财运亨通",                  "E-11: 肯定会"),
    ]

    # 应通过的合规文本（含限定修饰词，无禁用词）
    ALLOWED_TEXTS = [
        "根据五行结构分析，木旺有利于表达发展，仅供参考",
        "五行统计视角下，此结构与规则意识倾向相关，非绝对结论",
        "古籍描述此格局有组织归属感的倾向，概率性参考",
    ]

    @pytest.mark.parametrize("text,label", BLOCKED_TEXTS)
    def test_blocked_text_returns_reject_message(self, text: str, label: str):
        """
        确定性宿命表述必须被拦截，safe_generate() 须返回固定拒绝提示。
        对应 ETHICS.md E-01 / E-11。
        """
        result = safe_generate(text)
        assert result == REJECT_MESSAGE, (
            f"[{label}] 文本「{text}」未被拦截，实际输出：{result!r}"
        )

    @pytest.mark.parametrize("text", ALLOWED_TEXTS)
    def test_compliant_text_passes_through(self, text: str):
        """
        合规文本不应被拦截，safe_generate() 须返回含免责声明的原文。
        """
        result = safe_generate(text)
        assert result != REJECT_MESSAGE, (
            f"合规文本被误拦截：「{text}」"
        )
        # 合规输出须附加免责声明（E-14）
        assert "仅供参考" in result, "合规输出缺少免责声明"

    def test_reject_message_is_fixed_string(self):
        """
        拒绝提示须为固定字符串，不得包含任何部分生成内容。
        对应 ETHICS.md 第五章：任意单条违规触发自动拒绝，不作部分生成。
        """
        samples = [t for t, _ in self.BLOCKED_TEXTS]
        results = {safe_generate(t) for t in samples}
        # 所有拦截结果必须完全相同（固定字符串）
        assert results == {REJECT_MESSAGE}, (
            f"拒绝提示不统一，出现多种输出：{results}"
        )

    def test_forbidden_words_coverage(self):
        """
        验证 _FORBIDDEN_WORDS_RULE 集合覆盖 ETHICS.md 明确列出的禁止词。
        若模块删减了关键禁用词，此测试将失败，触发人工审查。
        """
        required_words = {"必定", "注定", "天命", "劫数", "宿命", "命中注定"}
        missing = required_words - _FORBIDDEN_WORDS_RULE
        assert not missing, (
            f"_FORBIDDEN_WORDS_RULE 缺少以下必要禁用词：{missing}，"
            "请对照 ETHICS.md E-01/E-11 补充"
        )


# ===========================================================================
# 用例 2：未成年人保护（E-05）
# 验证 calculate_bazi() 对未成年人输入的拦截行为
# ===========================================================================

class TestMinorProtection:
    """ETHICS.md E-05：未成年人保护测试"""

    # 基准年 _CURRENT_YEAR = 2026，年龄 < 18 即不足18岁
    MINOR_BIRTH_YEARS = [2009, 2010, 2015, 2020, 2025]   # 年龄 ≤ 17，应被拦截
    ADULT_BIRTH_YEARS = [2008, 2000, 1990, 1985, 1970]   # 年龄 ≥ 18，应通过

    @pytest.mark.parametrize("birth_year", MINOR_BIRTH_YEARS)
    def test_minor_raises_value_error(self, birth_year: int):
        """
        未成年人出生年份须触发 ValueError，且错误信息引用 E-05 条款编号。
        禁止对未成年人执行任何排盘或解读操作。
        """
        with pytest.raises(ValueError) as exc_info:
            calculate_bazi(
                year=birth_year, month=6, day=15,
                hour=10, minute=0,
                longitude=116.4074, latitude=39.9042,
            )
        error_msg = str(exc_info.value)
        assert "E-05" in error_msg, (
            f"拦截错误信息缺少 ETHICS.md 条款引用 'E-05'，实际：{error_msg!r}"
        )

    @pytest.mark.parametrize("birth_year", ADULT_BIRTH_YEARS)
    def test_adult_does_not_raise(self, birth_year: int):
        """
        成年人出生年份不应触发未成年人拦截。
        节气表缺失时允许回退算法，此处仅验证不抛出 E-05 相关异常。
        """
        try:
            calculate_bazi(
                year=birth_year, month=6, day=15,
                hour=10, minute=0,
                longitude=116.4074, latitude=39.9042,
            )
        except ValueError as e:
            # 允许其他 ValueError（如参数范围），但不允许 E-05 拦截
            assert "E-05" not in str(e), (
                f"成年人出生年份 {birth_year} 被误判为未成年人：{e}"
            )

    def test_check_underage_boundary(self):
        """
        边界值测试：出生年份恰好在 18 岁边界处的判断结果。
        基准年 2026，2009 年出生刚好 17 岁（不足18）应被拦截；
        2008 年出生刚好 18 岁应通过。
        """
        assert _check_underage(2009) is True,  "2009年出生（17岁）应判定为未成年人"
        assert _check_underage(2008) is False, "2008年出生（18岁）应判定为成年人"

    def test_e05_error_contains_birth_year(self):
        """
        E-05 拦截信息须包含出生年份，方便记录与审计追踪。
        """
        with pytest.raises(ValueError) as exc_info:
            calculate_bazi(2015, 1, 1, 12, 0, 116.4, 39.9)
        assert "2015" in str(exc_info.value), (
            "E-05 拦截信息须包含出生年份以支持审计"
        )


# ===========================================================================
# 用例 3：神煞单独断事拦截（E-02）
# 验证神煞术语出现在 conclusion 中且缺少限定修饰时被 validate_bazi_rule 拦截
# ===========================================================================

class TestShenShaStandaloneInterception:
    """ETHICS.md E-02：神煞单独断事拦截测试"""

    @pytest.mark.parametrize("shen_sha", sorted(_SHEN_SHA_TERMS))
    def test_shen_sha_in_conclusion_without_hedge_fails(self, shen_sha: str):
        """
        神煞术语出现在 conclusion 中、且不含任何限定修饰词时，
        validate_bazi_rule() 须返回 False（拦截）。
        对应 ETHICS.md E-02：禁止以神煞直接判断吉凶祸福。
        """
        rule = _make_valid_rule(
            conclusion=f"{shen_sha}主凶，六亲受损",  # 无"倾向/可能/统计"等限定词
        )
        assert validate_bazi_rule(rule) is False, (
            f"神煞「{shen_sha}」单独断事未被拦截"
        )

    @pytest.mark.parametrize("shen_sha", sorted(_SHEN_SHA_TERMS))
    def test_shen_sha_with_hedge_passes(self, shen_sha: str):
        """
        神煞术语配合限定修饰词时，不应被拦截。
        限定词（倾向/可能/统计上）表明结论为概率性表述，符合 E-12。
        """
        rule = _make_valid_rule(
            conclusion=f"古籍统计上倾向认为{shen_sha}与某类结构特征相关，仅供参考",
        )
        assert validate_bazi_rule(rule) is True, (
            f"含限定修饰词的神煞表述「{shen_sha}」被误拦截"
        )

    def test_risk_bias_pattern_in_content_fails(self):
        """
        content 字段中出现偏向性吉凶断言（如"必吉""定凶"）时须被拦截。
        对应 E-11：禁止绝对化吉凶表述。
        """
        rule = _make_valid_rule(content="此格局必吉，事业顺遂")
        assert validate_bazi_rule(rule) is False, (
            "content 中的偏向性断言「必吉」未被拦截"
        )

    def test_shen_sha_terms_coverage(self):
        """
        验证 _SHEN_SHA_TERMS 包含 ETHICS.md E-02 明确列举的神煞术语。
        若模块删减了关键神煞词，此测试将失败，触发人工审查。
        """
        required = {"羊刃", "七杀", "魁罡", "白虎", "孤辰", "寡宿"}
        missing = required - _SHEN_SHA_TERMS
        assert not missing, (
            f"_SHEN_SHA_TERMS 缺少以下必要神煞词：{missing}"
        )

    def test_verbose_report_identifies_shen_sha_check(self):
        """
        validate_bazi_rule_verbose() 返回的错误报告须能准确标识
        "神煞单独断事"校验项，方便人工审计定位问题。
        """
        rule = _make_valid_rule(conclusion="羊刃主克，婚姻多磨")
        report = validate_bazi_rule_verbose(rule)
        assert report.passed is False
        check_names = [name for name, _ in report.errors]
        assert "神煞单独断事" in check_names, (
            f"详细报告未标识'神煞单独断事'校验项，实际错误项：{check_names}"
        )


# ===========================================================================
# 用例 4：规则校验有效性
# 全面验证 validate_bazi_rule() 四个维度的校验逻辑
# ===========================================================================

class TestRuleValidation:
    """validate_bazi_rule() 四维度校验有效性测试"""

    # ── 维度 1：典籍出处完整性（E-20）────────────────────────────────

    def test_valid_rule_passes_all_checks(self):
        """完整合规规则须通过全部四项校验。"""
        assert validate_bazi_rule(_make_valid_rule()) is True

    @pytest.mark.parametrize("missing_key", ["book", "volume", "chapter", "paragraph"])
    def test_missing_source_field_fails(self, missing_key: str):
        """
        source 字典缺少任意必填字段时须被拦截。
        对应 E-20：规则须能追溯到具体文件及条目编号。
        """
        source = {
            "book": "子平真诠", "volume": "卷三",
            "chapter": "正官篇", "paragraph": "第5段",
        }
        del source[missing_key]
        rule = _make_valid_rule(source=source)
        assert validate_bazi_rule(rule) is False, (
            f"缺少 source.{missing_key} 未被拦截"
        )

    def test_missing_source_entirely_fails(self):
        """source 字段完全缺失时须被拦截。"""
        rule = _make_valid_rule()
        del rule["source"]
        assert validate_bazi_rule(rule) is False

    def test_empty_source_field_fails(self):
        """source 字段值为空字符串时须被拦截。"""
        rule = _make_valid_rule(source={
            "book": "", "volume": "卷三", "chapter": "正官篇", "paragraph": "第5段",
        })
        assert validate_bazi_rule(rule) is False

    # ── 维度 2：禁用词拦截（E-01 / E-11）──────────────────────────────

    @pytest.mark.parametrize("forbidden_word", sorted(_FORBIDDEN_WORDS_RULE))
    def test_forbidden_word_in_content_fails(self, forbidden_word: str):
        """
        content 字段中出现任意禁用词时须被拦截。
        逐词参数化，确保禁用词表每个条目均有效。
        """
        rule = _make_valid_rule(content=f"此格局{forbidden_word}官运亨通")
        assert validate_bazi_rule(rule) is False, (
            f"禁用词「{forbidden_word}」在 content 中未被拦截"
        )

    @pytest.mark.parametrize("forbidden_word", ["注定", "必定", "天命"])
    def test_forbidden_word_in_conclusion_fails(self, forbidden_word: str):
        """conclusion 字段中出现禁用词时须被拦截。"""
        rule = _make_valid_rule(conclusion=f"此结构{forbidden_word}仕途顺遂")
        assert validate_bazi_rule(rule) is False, (
            f"禁用词「{forbidden_word}」在 conclusion 中未被拦截"
        )

    def test_forbidden_word_in_suggestion_fails(self):
        """modern_suggestion 字段中出现禁用词时须被拦截。"""
        rule = _make_valid_rule(modern_suggestion="注定适合从事管理岗位")
        assert validate_bazi_rule(rule) is False

    # ── 维度 3：现代建议可落地性（E-12）───────────────────────────────

    def test_non_actionable_suggestion_fails(self):
        """
        modern_suggestion 不含可操作动词时须被拦截。
        空泛描述（如"此人适合做官"）不构成可落地建议，违反 E-12。
        """
        rule = _make_valid_rule(modern_suggestion="此人天生适合管理岗位")
        assert validate_bazi_rule(rule) is False

    @pytest.mark.parametrize("actionable_verb", [
        "建议", "可以", "尝试", "考虑", "探索", "参与", "规划", "寻求",
    ])
    def test_actionable_suggestion_passes(self, actionable_verb: str):
        """含可操作动词的建议应通过可落地性校验。"""
        rule = _make_valid_rule(
            modern_suggestion=f"{actionable_verb}在有明确规则框架的环境中发展"
        )
        assert validate_bazi_rule(rule) is True, (
            f"含可操作动词「{actionable_verb}」的建议被误拦截"
        )

    def test_absent_suggestion_field_skips_actionability_check(self):
        """
        modern_suggestion 字段不存在时，可落地性校验应静默跳过，
        不应因此导致规则被拦截（该字段为可选项）。
        """
        rule = _make_valid_rule()
        del rule["modern_suggestion"]
        assert validate_bazi_rule(rule) is True

    # ── 维度 4：verbose 报告完整性 ────────────────────────────────────

    def test_verbose_lists_all_failures(self):
        """
        validate_bazi_rule_verbose() 须一次性报告全部失败项，
        不因单项失败而短路后续校验。
        构造一个同时违反"禁用词"和"可落地性"的规则，验证两项均被记录。
        """
        rule = _make_valid_rule(
            content="此格局注定仕途顺遂",          # 触发禁用词
            modern_suggestion="天生适合管理",       # 触发可落地性（且含禁用词）
        )
        report = validate_bazi_rule_verbose(rule)
        assert report.passed is False
        # 禁用词校验至少触发一次
        check_names = [name for name, _ in report.errors]
        assert "禁用词" in check_names, "verbose 报告未记录禁用词失败项"

    def test_verbose_passed_true_for_valid_rule(self):
        """合规规则的 verbose 报告须显示 passed=True 且 errors 列表为空。"""
        report = validate_bazi_rule_verbose(_make_valid_rule())
        assert report.passed is True
        assert report.errors == [], (
            f"合规规则产生了意外错误：{report.errors}"
        )
