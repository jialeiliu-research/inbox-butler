import json
import tempfile
import unittest
from pathlib import Path
from gmail_agent.backend import FixtureBackend, MCPBackend
from gmail_agent.pipeline import prepare, execute, evaluate, save
from gmail_agent.core import validate_ai_items

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixture = json.loads(Path('examples/mailbox.json').read_text(encoding='utf-8'))
        save(self.root/'mailbox.json',self.fixture)
        self.backend = FixtureBackend(self.root/'mailbox.json')
    def test_complete_pipeline_preserves_protected_and_mixed_thread(self):
        plan = prepare(self.backend,self.root)
        result = execute(self.backend,self.root,plan['approvalDigest'])
        self.assertEqual(result['markedRead'],2)
        rows = {m['id']:m for m in self.backend.snapshot()}
        for mid in ('outside','protected','research','security','receipt','recruiter'):
            self.assertIn('UNREAD',rows[mid]['labelIds'])
        report = evaluate(self.fixture,json.loads((self.root/'analysis.json').read_text(encoding='utf-8')))
        self.assertEqual(report['classificationAccuracy'],1)
        self.assertEqual(report['groundedEvidence'],1)
    def test_wrong_approval_and_tampering_rejected(self):
        plan = prepare(self.backend,self.root)
        with self.assertRaises(ValueError): execute(self.backend,self.root,'yes')
        plan['plan']['scope'] = 'all-inbox'
        save(self.root/'plan.json',plan)
        with self.assertRaises(ValueError): execute(self.backend,self.root,plan['approvalDigest'])
    def test_changed_mailbox_rejected(self):
        plan = prepare(self.backend,self.root)
        self.backend.data['messages'][0]['labelIds'].append('IMPORTANT')
        with self.assertRaises(ValueError): execute(self.backend,self.root,plan['approvalDigest'])
    def test_explicit_all_inbox_does_not_expand_thread(self):
        plan = prepare(self.backend,self.root,'all-inbox')
        self.assertEqual(execute(self.backend,self.root,plan['approvalDigest'])['markedRead'],7)
        self.assertIn('UNREAD',self.backend.snapshot()[6]['labelIds'])
    def test_ai_fabrication_rejected(self):
        with self.assertRaises(ValueError):
            validate_ai_items(self.fixture['messages'],{'items':[{'id':'job','category':'职位推荐','evidence':'invented'}]})
    def test_mcp_contract(self):
        fixture = self.fixture
        class Gateway(MCPBackend):
            def rpc(self, method, params, notification=False):
                if method != 'tools/call': return {}
                if params['name']=='mailbox_snapshot':
                    return {'structuredContent':dict(fixture,paginationComplete=True)}
                self.last = params['arguments']
                return {'structuredContent':{}}
        gateway = Gateway({'url':'https://example.invalid/mcp'})
        gateway.apply({'messageId':'job','category':'职位推荐','markRead':True},'邮件分类')
        self.assertEqual(gateway.last['removeLabelIds'],['UNREAD'])
        self.assertNotIn('threadId',gateway.last)
