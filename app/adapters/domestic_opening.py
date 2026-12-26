"""Recheck the organizer's student entry window and the public Wuyi campus deadline."""
import argparse
from datetime import date, datetime, time, timedelta, timezone
import hashlib
from .studio_revision import sections as rule_sections
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup


HOME = "https://www.3chuang.net/"
INDEX = HOME + "api/news-notices/page?pageSize=20&type=notice&status=1&pageNum="
PDF_HOST = "sanchuang-bodao.oss-cn-hangzhou.aliyuncs.com"
SCHOOL = "https://www.wyu.edu.cn/xnzx_content.jsp?urltype=news.NewsContentUrl&wbtreeid=1108&wbnewsid=430041"
EDITION = "第十七届"
EDITION_PATTERN = r"第(?:十七|17)届"
DATE = r"(20\d{2})年(\d{1,2})月(\d{1,2})日"
CST = timezone(timedelta(hours=8))
REVISED = re.compile(r"延期|延长|推迟|提前|暂停|取消|终止|停止|更正|变更|调整|延至|变动|补充")
TEAM = r"(?:参赛队(?:伍)?|参赛团队|学生(?:参赛)?团队|团队|学生)"


def compact(value):
    return re.sub(r"\s+", "", str(value))


def day(groups):
    return date(*(int(n) for n in groups))


def midnight(value):
    return datetime.combine(value, time.min, CST)


def window(body, label):
    dates = re.findall(label + r"(?:时间)?[：:]?" + DATE + r"[-－—~～至到]+" + DATE, body)
    if len(set(dates)) != 1:
        raise ValueError(label + "没有唯一的起止日期，需要复核")
    start, end = day(dates[0][:3]), day(dates[0][3:])
    if end <= start:
        raise ValueError(label + "起止日期无效")
    return start, end


def call_and_updates(get):
    # This is the same published-notices listing used by the organizer's visitor UI.
    updates = []
    for page in range(1, 11):
        target = INDEX + str(page)
        final, raw, _ = get(target)
        if final != target:
            raise ValueError("组委会公开公告目录重定向，需重新确认来源")
        payload = json.loads(raw)
        if payload.get("code") != 200:
            raise ValueError("组委会未返回公开公告目录")
        rows = (payload.get("data") or {}).get("records") or []
        for row in rows:
            if row.get("regionId") != 0 or row.get("type") != "notice" or row.get("status") not in (True, 1):
                continue
            title = compact(row["title"])
            if re.search(EDITION_PATTERN + r"三创赛报名通知(?:和|及|与)规则$", title):
                return row, updates
            updates.append(row)
        if len(rows) < 20:
            break
    raise ValueError("公开公告目录未找到第十七届报名通知，不能确认有无后续变更")


def pdf_link(article, caption):
    soup = BeautifulSoup(article.get("content") or "", "html.parser")
    matches = set()
    for link in soup.select("a[href]"):
        if not re.search(caption, compact(link.get_text())):
            continue
        url = link["href"]
        parsed = urlsplit(url)
        if (parsed.scheme == "https" and parsed.netloc == PDF_HOST and
                parsed.path.startswith("/system/") and parsed.path.lower().endswith(".pdf")):
            matches.add(url)
    if len(matches) != 1:
        raise ValueError("组委会公告未给出可唯一核对的正式附件")
    return matches.pop()


def read_pdf(url, get, parse):
    final, raw, _ = get(url)
    if final != url or not raw.startswith(b"%PDF-"):
        raise ValueError("组委会报名文件跳转或缺少正式PDF")
    return compact(parse(raw, ".pdf"))


def revised_end(updates, original, get, parse):
    new_end, sources = original, []
    for item in sorted(updates, key=lambda r: r["createTime"]):
        title = compact(item["title"])
        if re.search(r"第(?:十八|18)届.*报名通知", title):
            raise ValueError("组委会发布新届报名公告，需重新核对届次、学籍及时间")
        if not REVISED.search(title) or not re.search(r"报名|参赛|赛事(?:时间|安排)|赛程", title):
            continue
        if re.search(r"^(?!.*第(?:十七|17)届).*第[\d一二三四五六七八九十]+届", title):
            continue
        if re.search(r"(?:校赛注册(?:及备案)?|校赛备案|承办单位|管理员|指导教师).{0,6}(?:报名|申请|备案)", title) and not re.search(TEAM + r"报名", title):
            continue
        soup = BeautifulSoup(item.get("content") or "", "html.parser")
        body = compact(soup.get_text())
        if not re.search(EDITION_PATTERN + r".{0,38}三创赛", title + body):
            raise ValueError("最新报名变更公告未明确届次，须复核：" + title[:65])
        if not re.search(TEAM + r"报名", body):
            # The publisher sometimes provides only the attachment on the article page.
            if not soup.select_one("a[href]"):
                raise ValueError("报名或赛程变更未列学生报名日期：" + title[:65])
            body = read_pdf(pdf_link(item, r"报名|变更|延期|调整|更正|补充"), get, parse)
        if re.search(r"暂停|取消|终止|停止", title + body):
            raise ValueError("最新组委会公告涉及暂停、取消或停止：" + title[:65])
        match = re.findall(TEAM + r"报名(?:截止(?:时间|日期)?|时间)?(?:[，：:]?)(?:延期|延长|推迟|提前|调整|更正|变更|延)[至到为]" + DATE, body)
        if len(set(match)) != 1:
            raise ValueError("最新变更未给出唯一的学生报名截止日：" + title[:65])
        new_end = day(match[0])
        sources.append(HOME + "?lan=cn#/news-notice-detail/" + str(int(item["id"])))
    return new_end, sources


def build(root, now, get, parse):
    final, raw, mime = get(HOME)
    portal = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
    if (final != HOME or mime not in ("text/html","application/xhtml+xml") or
            not portal.title or compact(portal.title.get_text()) != "三创赛" or
            not portal.select_one('script[type="module"][src]')):
        raise ValueError("三创赛官方报名站未返回可辨认的应用入口")
    call, updates = call_and_updates(get)
    source = pdf_link(call, EDITION_PATTERN + r"三创赛报名通知\.pdf$")
    body = read_pdf(source, get, parse)
    required = [EDITION_PATTERN + r"全国大学生电子商务.{0,15}挑战赛报名通知",
                r"经教育部批准设立的普通高等学校的全日制在校大学生",
                r"专科生、本科生、研究生", r"参赛团队包括3[—－-]5名学生", r"团队须经本校校赛负责人审核",
                r"香港特别行政区、澳门特别行政区.{0,24}高校申请承办各省级赛"]
    if not all(re.search(pattern, body) for pattern in required):
        raise ValueError("第十七届组委会报名PDF的学籍、队伍或承办条款变化，须复核")
    campus_open, campus_end = window(body, r"校赛注册及备案")
    start, original = window(body, r"参赛队报名")
    end, changes = revised_end(updates, original, get, parse)
    if end <= start or end - start >= timedelta(days=365):
        raise ValueError("调整后的学生报名日期超出本届合理区间")
    wyu, detail, evidence = root(start, now, get)
    entrance = HOME + "?lan=cn#/news-notice-detail/" + str(int(call["id"]))
    conditions = "须先由学校完成校赛备案。教育部批准设立的普通高校全日制专科、本科和研究生可3至5人组队，队长提交后由学校审核。港澳高校可申请承办省赛，学生学籍资格另待核实。"
    label = f"组委会学生报名 {end.isoformat()} 截止（未公布时刻）"
    registration = dict(url=HOME, edition="第十七届（2026–2027）", opens_at=midnight(start).isoformat(),
                        closes_at=midnight(end).isoformat(), deadline_label=label, date_only=True,
                        opens_label=f"{start.isoformat()} 开放", conditions=conditions,
                        regions={"mainland":"conditional", "hk":"unknown", "mo":"unknown"},
                        eligible_levels=["associate","undergraduate","master","doctor"],
                        verified_at=now.isoformat(timespec="seconds"), wyu_verified=bool(wyu),
                        wyu_closes_at=midnight(wyu).isoformat() if wyu else "", wyu_deadline_label="",
                        evidence_urls=[entrance, source, *changes, *evidence],
                        milestones=[{"label":"学校注册备案开始","date":campus_open.isoformat()},
                                    {"label":"学校注册备案截止","date":campus_end.isoformat()}])
    if wyu:
        registration["wyu_deadline_label"] = f"五邑校内入库 {wyu.isoformat()} 截止（未公布时刻）" if wyu <= end else label
    row = dict(id=hashlib.sha256(entrance.encode()).hexdigest()[:22], competition_id="guide-20", guide="guide-20",
               source_id="national-sanchuang", source="全国大学生电子商务三创赛竞赛组织委员会",
               title="第十七届全国大学生电子商务“创新、创意及创业”挑战赛报名通知和规则",
               series="全国大学生电子商务“创新、创意及创业”挑战赛", url=entrance, deadline=end.isoformat(),
               published=str(call["createTime"])[:10], category="创新与项目实践", audience=conditions,
               knowledge=["电子商务","商业策划","团队协作"], registration=registration,
               phase="已截止" if now >= midnight(end) else "尚未开放" if now < midnight(start) else "可报名",
               collection_status="ok", external_only=True, rule_sections=rule_sections(body), body_hash=hashlib.sha256(body.encode()).hexdigest())
    return row, detail
