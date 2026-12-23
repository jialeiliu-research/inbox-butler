import json
from pathlib import Path
from .core import analyze, build_plan, brief_markdown, digest, normalize, validate_ai_items

def save(path, value):
    Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')

def prepare(backend, directory, scope='low-value', ai_response=None, classifier=None):
    directory = Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    messages = backend.snapshot()
    if classifier is not None and ai_response is not None:
        raise ValueError('Choose model invocation or imported response')
    if classifier is not None: ai_response = classifier.classify(messages)
    overrides = validate_ai_items(messages, ai_response) if ai_response is not None else None
    analysis = analyze(messages, overrides=overrides)
    plan = build_plan(analysis,scope,backend.name,backend.account)
    save(directory/'snapshot.json', messages)
    save(directory/'analysis.json', analysis)
    save(directory/'plan.json', plan)
    save(directory/'classification.json', classifier.metrics if classifier is not None else
         {'mode':'imported-model-output' if ai_response is not None else 'rule-baseline'})
    (directory/'brief.md').write_text(brief_markdown(analysis,plan),encoding='utf-8')
    return plan

def execute(backend, directory, approval):
    directory = Path(directory)
    envelope = json.loads((directory/'plan.json').read_text(encoding='utf-8'))
    plan = envelope['plan']
    if approval != digest(plan) or approval != envelope['approvalDigest']:
        raise ValueError('Approval digest mismatch; regenerate and review the plan')
    if plan['backend'] != backend.name or plan['account'] != backend.account:
        raise ValueError('Backend/account mismatch')
    before = backend.snapshot()
    if digest([normalize(m) for m in before]) != plan['snapshotDigest']:
        raise ValueError('Mailbox changed; prepare a fresh plan before executing')
    results = []
    try:
        for action in plan['actions']:
            backend.apply(action,plan['labelPrefix'])
            results.append(action['messageId'])
    except Exception:
        save(directory/'execution.json', {'status':'partial','completedIds':results})
        raise
    after = {m['id']:m for m in backend.snapshot()}
    failures = []
    for action in plan['actions']:
        labels = after.get(action['messageId'],{}).get('labelIds',[])
        if (action['markRead'] and 'UNREAD' in labels) or plan['labelPrefix']+'/'+action['category'] not in labels:
            failures.append(action['messageId'])
    result = {'status':'verified' if not failures else 'verification-failed',
              'completedIds':results,'failedIds':failures,
              'markedRead':sum(a['markRead'] for a in plan['actions'])}
    save(directory/'execution.json', result)
    if failures: raise RuntimeError('Fresh verification failed')
    return result

def evaluate(fixture, analysis, mode='rule-baseline'):
    from .core import CATEGORIES, PROTECTED
    expected = {m['id']:m['expectedCategory'] for m in fixture['messages']}
    ids = [a['message']['id'] for a in analysis]
    if not expected or len(expected) != len(fixture['messages']) or len(ids) != len(set(ids)) or set(ids) != set(expected):
        raise ValueError('Evaluation requires exactly the complete nonempty fixture')
    if any(category not in CATEGORIES for category in expected.values()):
        raise ValueError('Invalid expected category')
    correct = sum(a['category']==expected[a['message']['id']] for a in analysis)
    grounded = sum(a['evidence'] in (a['message']['subject']+' '+a['message']['body']+' '+a['message']['snippet']) for a in analysis)
    result = {'mode':'synthetic '+mode,'messages':len(analysis),
            'classificationAccuracy':correct/len(analysis),'groundedEvidence':grounded/len(analysis),
            'protectedLowValueErrors':sum(a['lowValue'] and (expected[a['message']['id']] in PROTECTED or
                   bool(set(a['message']['labelIds']) & {'IMPORTANT','STARRED'})) for a in analysis)}
    result['categoryErrors'] = [{'messageId':a['message']['id'],'expected':expected[a['message']['id']],
                               'actual':a['category']} for a in analysis if a['category'] != expected[a['message']['id']]]
    result['perCategory'] = {category:{'total':sum(e==category for e in expected.values()),
                           'correct':sum(expected[a['message']['id']]==category and a['category']==category for a in analysis)}
                           for category in CATEGORIES if category in expected.values()}
    truth = {m['id']:m['expectedMarkRead'] for m in fixture['messages'] if 'expectedMarkRead' in m}
    if truth:
        if set(truth)!=set(expected) or any(type(v) is not bool for v in truth.values()):
            raise ValueError('Action expectations must cover every message with booleans')
        actions = {a['messageId']:a['markRead'] for a in build_plan(analysis)['plan']['actions']}
        result['markReadErrors'] = [{'messageId':mid,'expected':value,'actual':actions.get(mid,False)}
                                  for mid,value in truth.items() if value != actions.get(mid,False)]
        result['markReadAccuracy'] = 1-len(result['markReadErrors'])/len(truth)
    return result
