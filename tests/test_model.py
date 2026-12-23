import io
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch
from gmail_agent.backend import FixtureBackend
from gmail_agent.model import ModelClassifier, NoRedirect
from gmail_agent.pipeline import prepare, execute, evaluate, save
from gmail_agent.core import analyze, validate_ai_items

class FakeEndpoint:
    def __init__(self, categories, corrupt=False, refuse=False):
        self.categories=categories; self.requests=[]; self.corrupt=corrupt; self.refuse=refuse
    def open(self, request, timeout):
        data=json.loads(request.data); self.requests.append(data)
        if self.refuse: raise urllib.error.URLError('private provider response')
        rows=json.loads(data['messages'][1]['content'])['emails']
        items=[{'id':r['id'],'category':self.categories[r['id']],'evidence':r['body']} for r in rows]
        if self.corrupt: items[0]['evidence']='Invented evidence'
        return io.BytesIO(json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'items':items})}}],
                            'usage':{'prompt_tokens':10,'completion_tokens':5,'total_tokens':15}}).encode())

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.fixture=json.loads(Path('examples/mailbox.json').read_text(encoding='utf-8'))
        self.categories={m['id']:m['expectedCategory'] for m in self.fixture['messages']}
        self.config={'url':'https://model.example.invalid/v1/chat/completions','model':'test-model','batchSize':3}
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def test_model_prepare_approval_execute_and_provenance(self):
        endpoint=FakeEndpoint(self.categories)
        model=ModelClassifier(self.config,endpoint)
        save(self.root/'mailbox.json',self.fixture)
        backend=FixtureBackend(self.root/'mailbox.json')
        with patch.dict(os.environ,{'MAIL_MODEL_API_KEY':'synthetic-test-only'}):
            plan=prepare(backend,self.root,classifier=model)
        self.assertEqual(len(endpoint.requests),3)
        self.assertEqual(model.metrics['requests'],3)
        self.assertEqual(execute(backend,self.root,plan['approvalDigest'])['markedRead'],2)
        provenance=json.loads((self.root/'classification.json').read_text(encoding='utf-8'))
        self.assertEqual(provenance['mode'],'model')
        self.assertNotIn('synthetic-test-only',(self.root/'classification.json').read_text(encoding='utf-8'))
        report=evaluate(self.fixture,json.loads((self.root/'analysis.json').read_text(encoding='utf-8')),'model')
        self.assertEqual(report['mode'],'synthetic model')
    def test_bad_evidence_does_not_emit_plan(self):
        save(self.root/'mailbox.json',self.fixture)
        with patch.dict(os.environ,{'MAIL_MODEL_API_KEY':'synthetic-test-only'}):
            with self.assertRaises(ValueError):
                prepare(FixtureBackend(self.root/'mailbox.json'),self.root,
                        classifier=ModelClassifier(self.config,FakeEndpoint(self.categories,corrupt=True)))
        self.assertFalse((self.root/'plan.json').exists())
    def test_provider_failure_does_not_expose_body(self):
        with patch.dict(os.environ,{'MAIL_MODEL_API_KEY':'synthetic-test-only'}):
            with self.assertRaises(ValueError) as result:
                ModelClassifier(self.config,FakeEndpoint(self.categories,refuse=True)).classify(self.fixture['messages'])
        self.assertNotIn('private provider response',str(result.exception))
    def test_redirects_and_invalid_endpoint_rejected(self):
        self.assertIsNone(NoRedirect().redirect_request(None,None,302,'',{},'https://other.example.invalid'))
        for url in ('http://example.invalid','https://example.invalid/#fragment','https://example.invalid?key=x'):
            with self.assertRaises(ValueError): ModelClassifier(dict(self.config,url=url))
    def test_model_cannot_demote_rule_protected_mail(self):
        rows=self.fixture['messages']
        overrides={r['id']:{'id':r['id'],'category':'营销订阅','evidence':r['body']} for r in rows}
        analysis=analyze(rows,overrides=validate_ai_items(rows,{'items':list(overrides.values())}))
        for item in analysis:
            if item['message']['id'] in ('security','research','receipt','recruiter','protected'):
                self.assertFalse(item['lowValue'])
    def test_oversized_message_not_truncated_or_sent(self):
        endpoint=FakeEndpoint(self.categories)
        row=dict(self.fixture['messages'][0],body='x'*2000)
        model=ModelClassifier(dict(self.config,maxBatchChars=1000),endpoint)
        with patch.dict(os.environ,{'MAIL_MODEL_API_KEY':'synthetic-test-only'}):
            with self.assertRaises(ValueError): model.classify([row])
        self.assertEqual(endpoint.requests,[])
