"""Participation geography for a competition or one of its notices."""
import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit


def norm(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", str(text or ""))).casefold()


def scope(region, label, eligibility, source, url, locality, access, areas, school=""):
    return dict(region=region, regions=[region] if region!="unknown" else [], label=label, eligibility=eligibility, source=source, url=url,
                locality=locality, access=access, mainland_eligible=areas[0], hk_eligible=areas[1],
                mo_eligible=areas[2], school_only=bool(school), school=school,
                school_evidence_url=url if school else "",
                evidence=[dict(source=source, url=url, detail=eligibility)] if url else [])


WORLD = (True, True, True)
CHINA = (True, None, None)
COMAP = "https://www.contest.comap.com/undergraduate/contests/mcm/"
MS = "https://imaginecup.microsoft.com/en-us/"
UNU = "https://unu.edu/macau/news"
POLY = "https://www.polyu.edu.hk/kteo/competitions-and-events/polyu-ifc/polyu-ifc-2026/"
POLICY_PDF = ("https://www.polyu.edu.hk/kteo/-/media/department/kteo/content/entrepreneurship_polyventures/"
              "future-challenge/ifc2026/polyuifc2026_terms-and-conditions-_final-version.pdf")
MACAU_CALL = UNU + "/ai-sdgs-global-youth-ai-future-innovation-competition-2026-call-applications"

SOURCES = {
    "comap": ("guide-6", "美国大学生数学建模竞赛（MCM/ICM）",
              scope("international", "国际 · 同校本科生可组队", "面向各地本科及以下学生。每队 1–3 名同校学生，由指导老师报名。",
                    "COMAP · 竞赛规则", COMAP+"instructions.html", "跨国线上赛", "global", WORLD)),
    "imagine": ("global-imagine-student", "微软 Imagine Cup 学生创业赛道",
                scope("international", "国际 · 学生创业团队", "2027 学生赛道要求符合资格的学生创办人、年满 18 岁及已注册企业。"
                      "需符合成立时间、融资、微软技术与出口限制等条件。",
                      "Microsoft · 2027 参赛资格", MS+"Support/FAQ", "全球征集，适用条款的地域排除", "listed", WORLD)),
    "unu": ("global-unu-youth-ai", "联合国大学全球青年人工智能未来创新大赛",
            scope("international", "国际 · 澳门总决赛", "2026 征集面向各地个人、团队及企业，学生可按公开组条件提交。"
                  "要求英文材料，项目技术成熟度至少 TRL 6。",
                  "联合国大学澳门研究所 · 全球征集", MACAU_CALL, "全球征集 · 中国澳门决赛", "global", WORLD)),
    "polyu": ("global-polyu-ifc", "香港理工大学国际未来挑战赛",
              scope("international", "国际 · 香港及各赛区", "2026 年面向全球年满 18 岁的申请人，学生及非港理工成员均可参加。"
                    "分赛区的入驻、公司注册和领奖条件另见条款。",
                    "香港理工大学 · 第 7 条", POLICY_PDF, "包括中国香港、内地及海外赛区", "global", WORLD)),
}

from .international_extra import extra_sources
SOURCES.update(extra_sources(scope))
