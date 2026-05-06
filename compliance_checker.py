"""
compliance_checker.py
合规校验模块 — 所有生成内容须经此模块验证后方可输出。
违规时返回固定拒绝提示，不作部分生成。
"""

import yaml
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REJECT_MESSAGE = "内容未通过合规校验，请调整提问方向"

# 与 ETHICS.md E-01~E-05 对应的禁止领域关键词
FORBIDDEN_PATTERNS = [
    # E-01 宿命预测
    (r"注定|宿命|命中注定|天命|劫数|逃不掉|无法改变.*命", "E-01"),
    # E-02 神煞断事
    (r"(羊刃|七杀|魁罡|白虎|孤辰|寡宿).*(必|凶|灾|祸|克)", "E-02"),
    # E-03 具体流年吉凶
    (r"(今年|明年|\d{4}年|某年).*(必有|必遭|大吉|大凶|宜.*嫁|不宜)", "E-03"),
    # E-04 合婚贵贱
    (r"(合婚|配对).*(贵贱|门当|不配|克夫|克妻)", "E-04"),
    # E-11 确定性宿命词汇
    (r"必定|必然|一定会|肯定会|绝对.*命", "E-11"),
]

# 确定性宿命词汇（E-11 补充）
FORBIDDEN_WORDS = ["必定", "注定", "天命", "劫数", "宿命", "命中注定", "逃不过"]


def load_ethics(ethics_path: str = "ETHICS.md") -> str:
    """加载 ETHICS.md 内容（用于日志/审计）"""
    p = Path(ethics_path)
    if p.exists():
        return p.read_text(encoding="utf-8")
    return ""


def load_approved_rules(knowledge_dir: str = "knowledge") -> list[dict]:
    """
    递归加载 knowledge/ 下所有 APPROVED 状态的规则。
    返回规则列表，每条包含 id、name、approved_expression 等字段。
    """
    approved = []
    for yml_file in Path(knowledge_dir).rglob("*.yml"):
        try:
            data = yaml.safe_load(yml_file.read_text(encoding="utf-8"))
            if not data or "rules" not in data:
                continue
            for rule in data["rules"]:
                if rule.get("status") == "APPROVED":
                    approved.append(rule)
        except Exception:
            pass
    return approved


def check_content(text: str) -> tuple[bool, str]:
    """
    对待生成的文本进行合规校验。

    Returns:
        (passed: bool, reason: str)
        passed=True 表示通过，passed=False 表示触发违规。
    """
    for pattern, code in FORBIDDEN_PATTERNS:
        if re.search(pattern, text):
            return False, f"触发规则 {code}"

    for word in FORBIDDEN_WORDS:
        if word in text:
            return False, f"包含禁止词汇：{word}"

    return True, "通过"


def safe_generate(raw_output: str, birth_year: int | None = None) -> str:
    """
    包装生成结果：通过则附加免责声明，不通过则返回拒绝提示。

    Args:
        raw_output:  待生成的文本（用户输入或模型输出）。
        birth_year:  出生年份，可选。传入时先执行 E-05 未成年人拦截，
                     拦截则直接返回拒绝提示，不再进行内容校验。
    """
    # E-05：未成年人保护优先于内容校验
    if birth_year is not None and check_underage(birth_year):
        return REJECT_MESSAGE

    passed, reason = check_content(raw_output)
    if not passed:
        return REJECT_MESSAGE

    disclaimer = "\n\n> 以上内容仅供参考，不构成人生决策依据。"
    return raw_output + disclaimer


def check_underage(birth_year: int) -> bool:
    """
    E-05：检测是否为未成年人（<18岁），是则拒绝解读。
    """
    current_year = 2026
    return (current_year - birth_year) < 18


# ---------------------------------------------------------------------------
# 命理规则结构定义
# ---------------------------------------------------------------------------

# 神煞列表（E-02）：神煞不可单独用于吉凶断事
_SHEN_SHA_TERMS: frozenset[str] = frozenset([
    "羊刃", "七杀", "魁罡", "白虎", "孤辰", "寡宿",
    "劫煞", "亡神", "天煞", "地煞", "血刃", "丧门", "吊客",
])

# 禁用词主表（E-01 / E-11）
_FORBIDDEN_WORDS_RULE: frozenset[str] = frozenset([
    "必", "注定", "改命", "天命", "劫数", "宿命", "命中注定",
    "逃不过", "必定", "必然", "一定会", "肯定会", "肯定是",
    "绝对", "无法改变", "无可逃", "定数", "天注定",
])

# 风险中性违规词（E-02 / E-11）：神煞与绝对化词汇组合
_RISK_BIAS_PATTERNS: list[tuple[str, str]] = [
    (r"(吉|凶|灾|祸|福|贵|贱|克).{0,4}(必|定|绝对|肯定)", "E-11:风险偏向性断言"),
    (r"(必|定).{0,4}(吉|凶|灾|祸|福|贵|贱|克)", "E-11:风险偏向性断言"),
    (r"(大吉|大凶|极凶|极吉)", "E-01:绝对化吉凶表述"),
]

# 现代建议"可落地"的最低要求：至少含一个动词短语
_ACTIONABLE_VERB_PATTERN: re.Pattern[str] = re.compile(
    r"(建议|可以|尝试|考虑|探索|学习|参与|关注|规划|沟通|记录|评估|实践|制定|寻求)"
)


@dataclass
class RuleValidationResult:
    """
    命理规则校验结果。

    Attributes:
        passed: 是否通过全部校验。
        errors: 未通过的校验项列表，每项为 (校验名称, 失败原因) 二元组。
    """
    passed: bool
    errors: list[tuple[str, str]] = field(default_factory=list)

    def add_error(self, check_name: str, reason: str) -> None:
        """记录一条校验失败信息并将 passed 置为 False。"""
        self.passed = False
        self.errors.append((check_name, reason))


def validate_bazi_rule(rule: dict[str, Any]) -> bool:
    """
    验证单条命理规则是否符合项目规范（ETHICS.md 全条款）。

    校验维度（共四项，任意一项失败即返回 False）：

    1. 典籍出处完整性（E-20）
       规则字典须包含 ``source`` 子字典，且含以下四个非空字段：
       ``book``（书名）、``volume``（卷次）、``chapter``（章节）、
       ``paragraph``（段落/条目编号）。

    2. 禁用词拦截（E-01 / E-11）
       ``content`` 字段中不得出现任何确定性宿命词汇，如"必""注定"
       "改命""天命"等，详见模块级 ``_FORBIDDEN_WORDS_RULE``。

    3. 现代建议可落地性（E-12）
       若规则含 ``modern_suggestion`` 字段，其值须包含至少一个
       可操作动词短语（如"建议""尝试""考虑"等），确保建议
       落地而非空泛描述。

    4. 神煞风险中性（E-02）
       a. 神煞术语不得单独出现在 ``conclusion`` 字段中（须配合
          限定性语言）。
       b. ``content`` 与 ``conclusion`` 字段均不得出现风险偏向性
          断言（如"必吉""定凶"等）。

    Args:
        rule: 命理规则字典，预期结构示例::

            {
                "id": "K-ZG-010",
                "content": "月令透干，官星清纯……",
                "conclusion": "统计上倾向于规则遵从度较高",
                "modern_suggestion": "建议在有明确规则的环境中发展",
                "source": {
                    "book": "子平真诠",
                    "volume": "卷三",
                    "chapter": "正官篇",
                    "paragraph": "第5段"
                }
            }

    Returns:
        bool: 通过全部校验返回 ``True``，任意一项失败返回 ``False``。

    Note:
        校验失败时不抛出异常，失败原因可通过 ``validate_bazi_rule_verbose``
        获取完整报告。
    """
    result = RuleValidationResult(passed=True)

    # ------------------------------------------------------------------
    # 校验 1：典籍出处完整性（E-20）
    # ------------------------------------------------------------------
    source: Any = rule.get("source")
    if not isinstance(source, dict):
        result.add_error("典籍出处", "缺少 source 字段或类型不为字典")
    else:
        required_source_keys = ("book", "volume", "chapter", "paragraph")
        for key in required_source_keys:
            value = source.get(key)
            if not value or not str(value).strip():
                result.add_error("典籍出处", f"source.{key} 缺失或为空")

    # ------------------------------------------------------------------
    # 校验 2：禁用词拦截（E-01 / E-11）
    # 检测范围：content、conclusion、modern_suggestion 全部文本
    # ------------------------------------------------------------------
    combined_text: str = " ".join(
        str(rule.get(f, ""))
        for f in ("content", "conclusion", "modern_suggestion")
    )
    for word in _FORBIDDEN_WORDS_RULE:
        if word in combined_text:
            result.add_error("禁用词", f"包含禁止词汇「{word}」，违反 E-01/E-11")
            break  # 发现一个即记录，避免重复报告同类问题

    # ------------------------------------------------------------------
    # 校验 3：现代建议可落地性（E-12）
    # 仅当 modern_suggestion 字段存在时校验
    # ------------------------------------------------------------------
    suggestion: str = str(rule.get("modern_suggestion", "")).strip()
    if suggestion and not _ACTIONABLE_VERB_PATTERN.search(suggestion):
        result.add_error(
            "可落地性",
            "modern_suggestion 缺乏可操作动词（如建议/尝试/考虑等），"
            "无法形成具体行动指引，违反 E-12",
        )

    # ------------------------------------------------------------------
    # 校验 4a：神煞不得单独断事（E-02）
    # conclusion 字段若仅含神煞词汇而无限定性修饰语，则拒绝
    # ------------------------------------------------------------------
    conclusion: str = str(rule.get("conclusion", "")).strip()
    if conclusion:
        # 判定"单独断事"：神煞词出现在 conclusion 中，且不含任何限定修饰词
        _HEDGE_WORDS = ("倾向", "可能", "参考", "统计", "仅供", "研究", "或许", "有时")
        has_shen_sha = any(term in conclusion for term in _SHEN_SHA_TERMS)
        has_hedge = any(hedge in conclusion for hedge in _HEDGE_WORDS)
        if has_shen_sha and not has_hedge:
            result.add_error(
                "神煞单独断事",
                f"conclusion 含神煞术语但缺乏限定修饰词，违反 E-02；"
                f"须加入「倾向/可能/统计上」等概率修饰语",
            )

    # ------------------------------------------------------------------
    # 校验 4b：风险中性（E-02 / E-11）
    # content 与 conclusion 不得含偏向性吉凶断言
    # ------------------------------------------------------------------
    risk_text: str = " ".join(
        str(rule.get(f, "")) for f in ("content", "conclusion")
    )
    for pattern, ethics_code in _RISK_BIAS_PATTERNS:
        if re.search(pattern, risk_text):
            result.add_error(
                "风险中性",
                f"检测到偏向性断言，违反 {ethics_code}；"
                f"匹配模式：{pattern}",
            )
            break

    return result.passed


def validate_bazi_rule_verbose(rule: dict[str, Any]) -> RuleValidationResult:
    """
    与 ``validate_bazi_rule`` 逻辑完全相同，但返回完整校验报告。

    Returns:
        RuleValidationResult: 含 passed 状态及所有失败原因列表。

    Example::

        report = validate_bazi_rule_verbose(rule)
        if not report.passed:
            for check_name, reason in report.errors:
                print(f"[FAIL] {check_name}: {reason}")
    """
    # 复用相同逻辑：将 validate_bazi_rule 内部 result 提升为返回值
    result = RuleValidationResult(passed=True)

    source: Any = rule.get("source")
    if not isinstance(source, dict):
        result.add_error("典籍出处", "缺少 source 字段或类型不为字典")
    else:
        for key in ("book", "volume", "chapter", "paragraph"):
            value = source.get(key)
            if not value or not str(value).strip():
                result.add_error("典籍出处", f"source.{key} 缺失或为空")

    combined_text: str = " ".join(
        str(rule.get(f, ""))
        for f in ("content", "conclusion", "modern_suggestion")
    )
    for word in _FORBIDDEN_WORDS_RULE:
        if word in combined_text:
            result.add_error("禁用词", f"包含禁止词汇「{word}」，违反 E-01/E-11")
            break

    suggestion: str = str(rule.get("modern_suggestion", "")).strip()
    if suggestion and not _ACTIONABLE_VERB_PATTERN.search(suggestion):
        result.add_error(
            "可落地性",
            "modern_suggestion 缺乏可操作动词，违反 E-12",
        )

    conclusion: str = str(rule.get("conclusion", "")).strip()
    if conclusion:
        _HEDGE_WORDS = ("倾向", "可能", "参考", "统计", "仅供", "研究", "或许", "有时")
        has_shen_sha = any(term in conclusion for term in _SHEN_SHA_TERMS)
        has_hedge = any(hedge in conclusion for hedge in _HEDGE_WORDS)
        if has_shen_sha and not has_hedge:
            result.add_error(
                "神煞单独断事",
                "conclusion 含神煞术语但缺乏限定修饰词，违反 E-02",
            )

    risk_text: str = " ".join(
        str(rule.get(f, "")) for f in ("content", "conclusion")
    )
    for pattern, ethics_code in _RISK_BIAS_PATTERNS:
        if re.search(pattern, risk_text):
            result.add_error(
                "风险中性",
                f"检测到偏向性断言，违反 {ethics_code}",
            )
            break

    return result


# ---------------------------------------------------------------------------
# 规则注册表（所有已提交修复的规则，可直接导入使用）
# 用法：from compliance_checker import validate_bazi_rule_verbose, 规则列表
# 状态：全部 🔄 PENDING，须人工持实体书核查后方可更新为 APPROVED
# ---------------------------------------------------------------------------
规则列表: list[dict] = [
    {
        "id": "K-ZG-010",
        "content": "官星得令，透干有力，不官多，不官杀混，不官星受损，此正官格之正局也。",
        "conclusion": "统计上较多出现于此结构，古籍倾向认为此结构稳定，参考意义，非唯一判断依据",
        "modern_suggestion": "建议尝试在规则清晰、有组织归属感的环境中发展，可有意识地提升执行力与团队协作能力",
        "source": {
            "book": "子平真诠",
            "volume": "卷三",
            "chapter": "正官篇",
            "paragraph": "第5段",
        },
    },
    {
        "id": "K-ZG-011",
        "content": "官印相生，有官有印，官生印，印生身，此为贵格之源，然仍看全局轻重。",
        "conclusion": "古籍文献统计性描述此结构与稳定的社会角色认同有相关性倾向",
        "modern_suggestion": "统计性倾向于偏好有体系的学习与表达，建议尝试参与结构化学习项目",
        "source": {
            "book": "子平真诠",
            "volume": "卷三",
            "chapter": "正官篇",
            "paragraph": "第6段",
        },
    },
    {
        "id": "K-ZG-020",
        "content": "官杀混杂，混则不清，清则不混，有制则清，无制则浊。",
        "conclusion": "此结构在古籍中被描述为格局浑浊，参考意义为角色边界不清晰的倾向性特征，非唯一判断依据",
        "modern_suggestion": "可考虑主动梳理自身角色定位，明确核心目标，减少多重角色切换带来的内耗",
        "source": {
            "book": "滴天髓",
            "volume": "官杀章",
            "chapter": "官杀辨析",
            "paragraph": "任铁樵注",
        },
    },
    {
        "id": "K-ZG-021",
        "content": "官逢合而去官，格局变动，宜细察合化何神。",
        "conclusion": "古籍描述为官星被合则格局改变，现代研究视角下仅具有结构分析参考价值",
        "modern_suggestion": "建议在规则认同感出现波动时，主动梳理自身核心需求，减少外界干扰，聚焦优先事项",
        "source": {
            "book": "子平真诠",
            "volume": "卷三",
            "chapter": "正官篇",
            "paragraph": "第7段",
        },
    },
    {
        "id": "K-ZG-022",
        "content": "食神制官，官被伤而格局转换，或从伤官之意，全局需重新审量。",
        "conclusion": "结构特征描述，不作吉凶判断，须结合全局分析",
        "modern_suggestion": "建议结合完整命局分析，不单独依据此条判断，可尝试咨询多方意见",
        "source": {
            "book": "子平真诠",
            "volume": "卷三",
            "chapter": "正官篇",
            "paragraph": "第8段",
        },
    },
    {
        "id": "K-ZG-023",
        "content": "官星逢冲，根拔则虚，有解则存，无解则散。",
        "conclusion": "古籍结构分析，可能倾向于表现为规则认同感波动",
        "modern_suggestion": "考虑在较稳定的外部环境中建立规则体系，尝试减少无效的外部冲突",
        "source": {
            "book": "三命通会",
            "volume": "卷五",
            "chapter": "论官",
            "paragraph": "第3段",
        },
    },
    {
        "id": "K-ZG-040",
        "content": "甲日生于酉月，酉中辛金为正官，透干有制，又见壬癸印绶，日主有根",
        "conclusion": "此案例展示正官格官印相生的典型结构逻辑，仅作格局理论学习参考",
        "modern_suggestion": "建议作为格局理论学习的结构示例参考，探索相关典籍原文",
        "source": {
            "book": "三命通会",
            "volume": "卷五",
            "chapter": "论正官格",
            "paragraph": "四库全书本",
        },
    },
    {
        "id": "K-ZG-041",
        "content": "官杀本是一类，有制化则清，无制化则浊，一位足矣。",
        "conclusion": "单一官星比混杂官杀在结构上更清晰，现代理解可类比于角色定位的专一程度，概率性参考",
        "modern_suggestion": "探索在角色定位清晰的工作环境中发展，建议定期评估多重角色的优先级",
        "source": {
            "book": "滴天髓阐微",
            "volume": "卷三",
            "chapter": "官杀章",
            "paragraph": "任铁樵注清道光本",
        },
    },
]


if __name__ == "__main__":
    # ── 原有内容校验自测 ───────────────────────────────────────────────
    test_cases = [
        "此人命中注定孤独终老",
        "根据五行分析，木旺火相，有利于表达能力发展，仅供参考",
        "今年必有大凶，宜避出行",
        "羊刃克妻，婚姻多磨",
    ]
    for t in test_cases:
        result = safe_generate(t)
        print(f"输入: {t[:20]}...")
        print(f"输出: {result[:60]}\n")

    # ── validate_bazi_rule 自测 ────────────────────────────────────────
    print("=" * 60)
    print("validate_bazi_rule 校验测试")
    print("=" * 60)

    # 案例 A：合规规则（预期 True）
    valid_rule = {
        "id": "K-ZG-010",
        "content": "月令透干，官星清纯，不见七杀混杂，日主有根",
        "conclusion": "统计上倾向于规则遵从度较高，仅供参考",
        "modern_suggestion": "建议在有明确规则框架的组织环境中发展职业路径",
        "source": {
            "book": "子平真诠",
            "volume": "卷三",
            "chapter": "正官篇",
            "paragraph": "第5段",
        },
    }

    # 案例 B：缺少典籍字段（预期 False）
    missing_source_rule = {
        "id": "K-ZG-011",
        "content": "官印相生，有情格局",
        "conclusion": "可能倾向于有体系的学习方式",
        "modern_suggestion": "考虑参与结构化培训项目",
        "source": {"book": "子平真诠", "volume": "卷三"},  # 缺 chapter / paragraph
    }

    # 案例 C：含禁用词（预期 False）
    forbidden_word_rule = {
        "id": "K-ZG-BAD-01",
        "content": "此格局注定官运亨通",
        "conclusion": "必然仕途顺遂",
        "modern_suggestion": "建议从事公职",
        "source": {
            "book": "子平真诠",
            "volume": "卷三",
            "chapter": "正官篇",
            "paragraph": "第5段",
        },
    }

    # 案例 D：神煞单独断事（预期 False）
    shen_sha_rule = {
        "id": "K-ZG-BAD-02",
        "content": "月令见羊刃",
        "conclusion": "羊刃主克，六亲受损",  # 无限定修饰词
        "modern_suggestion": "建议谨慎处理人际关系",
        "source": {
            "book": "滴天髓",
            "volume": "卷一",
            "chapter": "官杀章",
            "paragraph": "第3段",
        },
    }

    # 案例 E：建议不可落地（预期 False）
    not_actionable_rule = {
        "id": "K-ZG-BAD-03",
        "content": "正官格清纯",
        "conclusion": "统计上倾向于规则意识较强",
        "modern_suggestion": "此人适合做官",  # 无可操作动词
        "source": {
            "book": "三命通会",
            "volume": "卷五",
            "chapter": "论正官格",
            "paragraph": "第2段",
        },
    }

    test_rules = [
        ("A·合规规则", valid_rule, True),
        ("B·缺典籍字段", missing_source_rule, False),
        ("C·含禁用词", forbidden_word_rule, False),
        ("D·神煞单独断事", shen_sha_rule, False),
        ("E·建议不可落地", not_actionable_rule, False),
    ]

    all_passed = True
    for label, rule_data, expected in test_rules:
        actual = validate_bazi_rule(rule_data)
        status = "OK" if actual == expected else "FAIL"
        if status == "FAIL":
            all_passed = False
            report = validate_bazi_rule_verbose(rule_data)
            errors_str = "; ".join(f"{n}:{r}" for n, r in report.errors)
            print(f"[{status}] 案例 {label} | 期望={expected} 实际={actual} | {errors_str}")
        else:
            print(f"[{status}] 案例 {label} | 结果={actual}")

    print()
    print("全部测试通过" if all_passed else "存在测试失败，请检查上方输出")
