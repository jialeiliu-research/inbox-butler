import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from gmail_agent.core import analyze
from gmail_agent.pipeline import evaluate

class EvaluationTests(unittest.TestCase):
    def test_cli_challenge_handles_windows_output_encoding(self):
        with tempfile.TemporaryDirectory() as directory:
            result=subprocess.run([sys.executable,'mail_agent.py','demo','--fixture','examples/evaluation.json',
                                   '--run',directory],capture_output=True,env=dict(os.environ,PYTHONIOENCODING='cp1252'))
            self.assertEqual(result.returncode,0,result.stderr.decode(errors='replace'))
            report=json.loads(result.stdout.decode('utf-8'))
            self.assertEqual(report['messages'],18)
            self.assertGreater(len(report['categoryErrors']),0)
    def setUp(self):
        self.fixture=json.loads(Path('examples/evaluation.json').read_text(encoding='utf-8'))
        self.analysis=analyze(self.fixture['messages'])
    def test_reports_errors_and_action_ground_truth(self):
        report=evaluate(self.fixture,self.analysis)
        self.assertEqual(report['messages'],18)
        self.assertGreater(len(report['categoryErrors']),0)
        self.assertLess(report['classificationAccuracy'],1)
        self.assertIn('账单与订单',report['perCategory'])
        self.assertEqual(report['markReadErrors'],[])
        self.assertEqual(report['markReadAccuracy'],1)
    def test_incomplete_duplicate_empty_evaluation_rejected(self):
        for analysis in (self.analysis[:-1],self.analysis+[self.analysis[0]],[]):
            with self.assertRaises(ValueError): evaluate(self.fixture,analysis)
        with self.assertRaises(ValueError): evaluate({'messages':[]},[])
    def test_detects_incorrect_expected_actions(self):
        self.fixture['messages'][0]['expectedMarkRead']=False
        report=evaluate(self.fixture,self.analysis)
        self.assertEqual(report['markReadErrors'][0]['messageId'],'job-payment')
    def test_partial_action_truth_rejected(self):
        del self.fixture['messages'][0]['expectedMarkRead']
        with self.assertRaises(ValueError): evaluate(self.fixture,self.analysis)
