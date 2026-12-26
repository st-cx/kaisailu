from datetime import datetime, timezone, timedelta
import hashlib,re
from urllib.parse import urljoin, urlsplit
from bs4 import BeautifulSoup
from .studio_revision import sections as rule_sections
from .contest_scope import COMAP,SOURCES
from .international_extra_watch import extra_adapters, attach_comap
def flat(text):
    return " ".join(text.split())


def require(text, *expressions):
    if not all(re.search(p,text,re.I) for p in expressions):
        raise ValueError("官网正文或参赛资格已改变，未能确认 "+", ".join(expressions)[:145])


def html(url,get):
    final,raw,mime=get(url)
    if urlsplit(final).hostname!=urlsplit(url).hostname or mime not in ("text/html","application/xhtml+xml"):
        raise ValueError("官网页面跳转到其他主机或未返回 HTML")
    soup=BeautifulSoup(raw,"html.parser")
    for node in soup.select("script,style,noscript,body > header,footer,nav"):
        node.decompose()
    doc=soup.find("main") or soup.find("article") or soup
    body=flat(doc.get_text(" ",strip=True))
    if len(body)<180:
        raise ValueError("网页缺少可核对的正文")
    meta=soup.select_one('meta[property="article:published_time"],meta[name="datePublished"]')
    stamp=meta.get("content","") if meta else ""
    if not stamp and urlsplit(final).hostname=="unu.edu":
        headline=doc.select_one("header.c-page-header")
        found=re.search(r"Date Published\s+(\d{1,2} [A-Za-z]{3} 20\d\d)",headline.get_text(" ",strip=True) if headline else "")
        if found:
            stamp=datetime.strptime(found[1],"%d %b %Y").date().isoformat()
    published=stamp[:10] if re.match(r"^20\d\d-\d\d-\d\d",stamp) else ""
    return final,doc,body,published


def row(key,page,title,category,knowledge,deadline="",phase=""):
    ident,name,rule=SOURCES[key]
    url,_,body,published=page
    if deadline:
        today=datetime.now(timezone(timedelta(hours=8))).date().isoformat()
        phase="可报名" if deadline>=today else "已截止"
    return dict(id=hashlib.sha256(url.encode()).hexdigest()[:22],url=url,title=title,source=rule["source"].split(" · ")[0],
                source_id="international-"+key,competition_id=ident,series=name,category=category,knowledge=knowledge,
                deadline=deadline,published=published,phase=phase,guide=ident if ident.startswith("guide-") else "",
                audience=rule["eligibility"],scope_evidence=rule,external_only=True,
                rule_sections=rule_sections(body), body_hash=hashlib.sha256(body.encode()).hexdigest())


def deadline_china(date_match,offset,hour,minute):
    if not date_match:
        return ""
    raw=date_match[1]
    try:
        dt=datetime.strptime(raw,"%B %d, %Y").replace(hour=hour,minute=minute,tzinfo=timezone(timedelta(hours=offset)))
    except ValueError:
        return ""
    return dt.astimezone(timezone(timedelta(hours=8))).date().isoformat()


def comap(get,parse):
    page=html(COMAP+"instructions.html",get)
    body=page[2]
    require(body,r"international contest",r"undergraduate",r"same school",r"MCM.{0,15}ICM")
    due=re.search(r"registration deadline.{0,90}?([A-Z][a-z]+ \d{1,2}, 20\d{2})",body,re.I)
    if not due:
        raise ValueError("COMAP 未公布可核验的本届报名截止日期")
    # Keep the publisher's date unless its time/zone is directly verified.
    exact=re.search(r"Registration Deadline:\s*Before 3:00 p\.m\. EST on \w+[,]?\s*([A-Z][a-z]+ \d{1,2}, 20\d{2})",body,re.I)
    entries=[row("comap",page,f"{due[1][-4:]} MCM/ICM 数学建模竞赛报名通知与规则","数学建模",["数学建模","英文写作"],
                 deadline_china(exact,-5,15,0))]
    attach_comap(entries[0],page,get)
    return entries

ADAPTERS=dict(comap=comap,**extra_adapters(html,row))
