import hashlib
import json
import re
from datetime import datetime, timezone

CATEGORIES = ('研究与协作','招聘与工作','账单与订单','账号安全','技术资讯','职位推荐','社交通知','营销订阅','其他')
PROTECTED = {'研究与协作','招聘与工作','账单与订单','账号安全'}

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def normalize(row):
    mid=row.get('id') or row.get('messageId')
    if not isinstance(mid,str) or not mid: raise ValueError('Message ID is required')
    return {'id':mid,'threadId':row.get('threadId',mid),'sender':row.get('sender','').lower(),
            'subject':row.get('subject',''),'body':row.get('body',row.get('plaintextBody','')),
            'snippet':row.get('snippet',''),'date':row.get('date',''),
            'labelIds':list(row.get('labelIds',[])),'viewUrl':row.get('viewUrl','')}

def classify(message):
    sender=message['sender']; subject=message['subject']; body=message['body'] or message['snippet']
    text=subject+' '+body
    # Sender and intent precede ambiguous job-title keywords.
    if re.search(r'jobalerts|jobs-listings|jobs-noreply|recs@search|job-alert',sender): return '职位推荐'
    if re.search(r'new device|logged into|security alert|new security key|passkey|verification code|安全提醒|新设备|验证码|密码重置',text,re.I): return '账号安全'
    if 'openreview.net' in sender or re.search(r'paper|submission|论文|评审|协作|提及了你',subject,re.I) or ('notion' in sender and re.search(r'shared|邀请|mention|提及|更新',subject,re.I)): return '研究与协作'
    if re.search(r'@myworkday.com|inmail-hit-reply|@nvidia.com|careers@|recruiter@|hr@',sender) or re.search(r'interview invitation|offer letter|入职通知|面试邀请',subject,re.I): return '招聘与工作'
    if re.search(r'payment failed|process payment|invoice|receipt|billing problem|付款失败|发票|收据|账单',text,re.I): return '账单与订单'
    if re.search(r'notifications-noreply|updates-noreply|info@twitter|notify@twitter|posts-recap|follow-suggestions',sender): return '社交通知'
    if re.search(r'announce@|newsletter@|marketing@|newsletter.artlist|personalized-digest|sale@',sender) or re.search(r'\b(?:save \d+%|discount|limited offer|sale ends)\b|优惠|促销',subject,re.I): return '营销订阅'
    if re.search(r'cursor|deeplearning|semanticscholar|overleaf|insomnia|openai|gemini|producthunt|craft.do',sender): return '技术资讯'
    return '其他'

def extract_evidence(message):
    text=message['body'] or message['snippet'] or message['subject']
    lines=[line.strip() for line in re.split(r'(?<=[.!?。！？])\s+|[\r\n]+',text)]
    cues=r'did not advance|not to move forward|withdrawn|application.*received|payment|利用|逻辑删除|新增|passkey|new device|open to.*talk|would love to chat|面试|拒绝|未进入|撤稿|收到.*申请'
    return next((line[:650] for line in lines if re.search(cues,line,re.I)),next((line[:650] for line in lines if line),'No body available'))

def subscriptions(message):
    text=message['body']
    found=[]
    for line in text.splitlines():
        if re.search(r'unsubscribe|退订|email preferences',line,re.I):
            found.extend(re.findall(r'https://[^\s<>\]\)]+',line))
    return list(dict.fromkeys(found))

def analyze(messages,now=None,overrides=None):
    now=now or datetime.now(timezone.utc); overrides=overrides or {}; result=[]
    seen=set()
    for raw in messages:
        m=normalize(raw)
        if m['id'] in seen: raise ValueError('Duplicate message ID: '+m['id'])
        seen.add(m['id']); category=overrides.get(m['id'],{}).get('category',classify(m))
        if category not in CATEGORIES: raise ValueError('Unknown category')
        try: age=(now-datetime.fromisoformat(m['date'].replace('Z','+00:00'))).total_seconds()/86400
        except (ValueError,TypeError): age=None
        protected=category in PROTECTED or classify(m) in PROTECTED or bool(set(m['labelIds'])&{'IMPORTANT','STARRED'})
        low_value=not protected and (category=='营销订阅' or (category=='职位推荐' and age is not None and age>30) or (category=='社交通知' and age is not None and age>7))
        evidence=overrides.get(m['id'],{}).get('evidence',extract_evidence(m))
        result.append({'message':m,'category':category,'protected':protected,'lowValue':low_value,'evidence':evidence,'unsubscribeLinks':subscriptions(m)})
    return result

def validate_ai_items(messages,response):
    rows={normalize(m)['id']:normalize(m) for m in messages}; result={}
    if not isinstance(response,dict) or not isinstance(response.get('items'),list): raise ValueError('AI response needs items')
    for item in response['items']:
        if not isinstance(item,dict) or set(item)!={'id','category','evidence'}: raise ValueError('Unexpected AI output fields')
        mid=item['id']; category=item['category']; evidence=item['evidence']
        if mid not in rows or mid in result or category not in CATEGORIES: raise ValueError('Invalid AI ID or category')
        source=rows[mid]['subject']+' '+rows[mid]['body']+' '+rows[mid]['snippet']
        if not isinstance(evidence,str) or not evidence.strip() or evidence not in source: raise ValueError('AI evidence must be an exact source quote')
        result[mid]=item
    if set(result)!=set(rows): raise ValueError('AI output must cover exactly the supplied messages')
    return result

def build_plan(analysis,scope='low-value',backend='fixture',account='',label_prefix='邮件分类'):
    if scope not in {'low-value','all-inbox'}: raise ValueError('Invalid scope')
    actions=[]
    for a in analysis:
        m=a['message']; labels=set(m['labelIds'])
        if labels&{'SPAM','TRASH','SENT','DRAFT'} or 'INBOX' not in labels: continue
        read='UNREAD' in labels and (scope=='all-inbox' or a['lowValue'])
        actions.append({'messageId':m['id'],'category':a['category'],'markRead':read})
    plan={'version':1,'backend':backend,'account':account,'scope':scope,'labelPrefix':label_prefix,
          'snapshotDigest':digest([a['message'] for a in analysis]),'actions':actions}
    return {'plan':plan,'approvalDigest':digest(plan)}

def brief_markdown(analysis,plan,limit=6):
    priority={'研究与协作':0,'招聘与工作':1,'账单与订单':2,'账号安全':3,'技术资讯':4,'其他':5}
    recent=sorted(analysis,key=lambda a:a['message']['date'],reverse=True)
    important=sorted((a for a in recent if a['category'] in PROTECTED),key=lambda a:priority[a['category']])[:limit]
    lines=['# 邮件简报','',f'已检查 {len(analysis)} 封邮件；计划标为已读 {sum(a["markRead"] for a in plan["plan"]["actions"])} 封。','',
           '下列内容为原邮件摘录。历史通知不代表当前状态，旧任务的完成情况需要核对。','']
    for a in important:
        m=a['message']; title=escape_markdown(m['subject'].replace('\n',' '))
        lines+=['## '+a['category']+' · '+title,'','日期：'+escape_markdown(m['date']),'','> '+escape_markdown(a['evidence']).replace('\n','\n> '),'']
        if re.fullmatch(r'https://[^\s<>()]+',m['viewUrl']): lines+=['[原邮件]('+m['viewUrl']+')','']
    candidates=[a for a in analysis if a['unsubscribeLinks']]
    if candidates:
        lines+=['## 订阅入口','', '仅列出邮件中的实际入口，未自动提交退订。','']
        for a in candidates:
            for link in a['unsubscribeLinks']: lines+=['- '+escape_markdown(a['message']['sender']+'：'+link)]
    lines+=['## 执行确认','', '确认简报和范围后，将 approvalDigest 传给 execute。','',plan['approvalDigest'],'']
    return '\n'.join(lines)

def escape_markdown(text):
    text=text.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')
    return re.sub(r'([\\`*{}\[\]()#+!_|])',r'\\\1',text)
