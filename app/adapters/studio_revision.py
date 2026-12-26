"""Classify changes in the public notice body already fetched by an adapter.

Keep hashes only. Ignore presentation, navigation and counters. No extra requests.
"""
import hashlib
import re
import unicodedata

MATCH = {
 '资格与组队':r'学籍|在校|在读|参赛(?:资格|对象|要求|人员|条件)|组队|团队成员|指导教师(?!签字|签名|签章|确认页)|跨校|不得参加|eligib|student[s ]|team size|enrolled|citizen|resident|born (?:after|before)',
 '截止与流程':r'截止|延期|报名时间|交件时间|时间安排|截至|报名期|初赛时间|决赛时间|deadline|close[sd]? on|by [a-z]+ \d{1,2}|registration period',
 '材料与规范':r'提交(?:材料|要求|方式|作品|演示|本人|电子|附件|项目|报名|签字|文档|视频)|报送(?:文件|材料|要求)|授权书|演示视频|作品说明|申报书|项目说明|承诺书|签字确认|上传|字数|作品规格|材料要求|计划书|作品要求|文件格式|著作权|原创|重复参赛|知识产权|禁止使用|submission requirement|original work|file (?:format|size)|copyright|must submit',
 '评分与答辩':r'评分|评审(?:方式|标准|细则|原则)|评选标准|答辩|分值|权重|得分|judging criteria|evaluation criteria|assessment criteria|scoring|rubric',
}

def sections(body):
    text=unicodedata.normalize('NFKC',body).casefold()
    text=re.sub(r'(?:浏览|阅读|点击)(?:量|次数)?\s*[:：]?\s*\d+\s*次?', '',text)
    text=re.sub(r'\s+',' ',text)[:600000]
    parts=re.split(r'(?<=[。！？;])|(?<=\.)\s+(?=[a-z])',text)
    result={}
    for key,pattern in MATCH.items():
        lines=[]
        for part in parts:
            for found in re.finditer(pattern,part):
                # Limit the neighbourhood for compact text and tables without punctuation.
                lines.append(part[max(0,found.start()-15):found.end()+100].replace(' ',''))
                if len(lines)>=180:break
            if len(lines)>=180:break
        if lines:result[key]=hashlib.sha256('\n'.join(sorted(set(lines))).encode('utf-8')).hexdigest()[:24]
    return result
