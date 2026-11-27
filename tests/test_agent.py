from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from research_scout.agent import Budget, ResearchAgent, validate_draft
from research_scout.agent_report import render_agent_html, write_agent_report
from research_scout.documents import Document, chunk_text, fetch_document
from research_scout.sources import fetch_article
from research_scout.models import Completion, ModelError, parse_completion
from research_scout.search import search_web
from research_scout.verification import validate_verdicts


TEXT = 'An output schema is optional. When a schema is supplied, the server must conform to it. Clients should validate the structured result.'


def document(sid='S1', text=TEXT, url='https://example.com/spec'):
    return Document(sid, url, url, 'Test specification', None, 'publication date unavailable',
                    sha256(text.encode()).hexdigest(), [{'id':sid+':P1','start':0,'end':len(text),'text':text}], text)


class Stub:
    calls = []
    def __init__(self, completion):
        self.result = completion
    def complete(self, *args, **kwargs):
        return self.result


class GroundingTests(unittest.TestCase):
    def test_article_fetch_requests_readable_representation(self):
        with patch('research_scout.sources.fetch') as fetch:
            fetch_article('https://github.com/org/repo/issues/1')
            self.assertEqual(fetch.call_args.kwargs['accept'], 'text/html, text/plain;q=0.9')

    def test_long_document_keeps_bounded_verifier_passages(self):
        body = 'General documentation. ' * 12000 + TEXT
        def read(url):
            return {'url': url, 'text': body, 'title': 'Long specification'}
        d = fetch_document({'url': 'https://example.com/spec'}, 'S1', 'output schema clients validate', read=read)
        self.assertGreater(len(d.text), 160000)
        self.assertEqual(len(d.passages), 6)
        self.assertTrue(any('Clients should validate' in p['text'] for p in d.passages))

    def test_search_requires_observed_native_activity(self):
        with self.assertRaisesRegex(ModelError, 'observed'):
            parse_completion('{"selected_urls":[]}', [], web=True)

    def test_unexpected_tools_rejected(self):
        for kind in ['command_execution','file_change','mcp_tool_call']:
            with self.assertRaises(ModelError):
                parse_completion('{}', [{'type':'item.completed','item':{'type':kind}}], web=False)

    def test_verifier_cannot_search(self):
        with self.assertRaises(ModelError):
            parse_completion('{}', [{'type':'item.completed','item':{'type':'web_search'}}], web=False)

    def test_generated_search_url_without_provenance_is_rejected(self):
        c=Completion({'selected_urls':['https://invented.example.com']}, [{'url':'https://example.com','title':'Source'}], ['query'], {})
        with self.assertRaises(ModelError):
            search_web(Stub(c), 'question')

    def test_search_selects_only_observed_results(self):
        c=Completion({'selected_urls':['https://example.com','https://invented.example.com']}, [{'url':'https://example.com','title':'Source'}], ['query'], {})
        results, log=search_web(Stub(c),'question')
        self.assertEqual([r['url'] for r in results],['https://example.com'])
        self.assertEqual(log['rejected_unobserved_urls'],['https://invented.example.com'])

    def test_unknown_draft_passage_rejected(self):
        with self.assertRaises(ValueError):
            validate_draft({'claims':[{'claim':'Schema optional','passage_ids':['S9:P1']}]},[document()])

    def verdict(self, quote='When a schema is supplied, the server must conform to it.', passage='S1:P1', status='supported'):
        return {'verdicts':[{'claim_id':'C1','verdict':status,'reason':'The quoted sentence states the requirement.',
                'evidence':[{'passage_id':passage,'quote':quote}]}]}

    def test_semantic_verdict_requires_exact_quote_and_offsets(self):
        result=validate_verdicts(self.verdict(),[{'id':'C1','claim':'The server must conform when a schema is supplied.'}],[document()])[0]
        self.assertEqual(result['verdict'],'supported')
        proof=result['evidence'][0]
        self.assertEqual(TEXT[proof['source_offset']:proof['source_offset']+len(proof['quote'])],proof['quote'])

    def test_fabricated_quote_is_downgraded(self):
        result=validate_verdicts(self.verdict(quote='The spec requires all tools to declare a schema.'),[{'id':'C1','claim':'All tools require schemas'}],[document()])[0]
        self.assertEqual(result['verdict'],'insufficient')
        self.assertFalse(result['evidence'])

    def test_invented_passage_is_downgraded(self):
        result=validate_verdicts(self.verdict(passage='S99:P2'),[{'id':'C1','claim':'A schema is optional'}],[document()])[0]
        self.assertEqual(result['verdict'],'insufficient')

    def test_missing_claim_verdict_rejected(self):
        with self.assertRaises(ValueError):
            validate_verdicts(self.verdict(),[{'id':'C1','claim':'A'},{'id':'C2','claim':'B'}],[document()])

    def test_chunk_offsets_reconstruct_text(self):
        text=' '.join('word'+str(i) for i in range(1500))
        chunks=chunk_text(text)
        self.assertTrue(len(chunks)>5)
        for c in chunks:
            self.assertEqual(c['text'],text[c['start']:c['end']])
            self.assertLessEqual(len(c['text']),1200)


class ScriptedModel:
    """Tests the controller; semantic correctness is separately checked by live evals."""
    def __init__(self):
        self.calls=[]
    def complete(self, stage, instructions, payload, schema, **kwargs):
        self.calls.append({'stage':stage})
        if stage=='plan':
            data={'subquestions':['Are schemas required?','What must conform?'],'queries':['schema requirement spec']}
        elif stage=='draft':
            data={'claims':[{'claim':'Output schemas are optional.','passage_ids':['S1:P1']}], 'gaps':['Check client validation strength.']}
        elif stage=='verify':
            data={'verdicts':[{'claim_id':payload['claims'][0]['id'],'verdict':'supported','reason':'The first sentence says it is optional.',
                  'evidence':[{'passage_id':'S1:P1','quote':'An output schema is optional.'}]}]}
        elif stage=='reflect':
            data={'open_questions':['Check client validation strength.'],'follow_up_queries':['client should validate output schema exceptions'],'done':False}
        else:
            raise AssertionError(stage)
        return Completion(data,[],[],{})


def fake_search(model,query):
    number=2 if 'client' in query else 1
    return [{'url':f'https://example.com/spec{number}','title':'Specification'}], {'query':query,'native_queries':[query],'results_observed':1,'selected_urls':[f'https://example.com/spec{number}'],'rejected_unobserved_urls':[]}


def fake_fetch(result,sid,question):
    text=TEXT if sid=='S1' else 'Clients should validate the result. Failure is an execution error and should be returned inside the result.'
    return document(sid,text,result['url'])


class ControllerTests(unittest.TestCase):
    def test_reusing_agent_does_not_mix_previous_run_usage(self):
        model = ScriptedModel()
        agent = ResearchAgent(model, search=fake_search, fetch=fake_fetch)
        first = agent.run('First question')
        second = agent.run('Second question')
        self.assertEqual(len(first['provider_calls']), len(second['provider_calls']))
        self.assertEqual(len(model.calls), 2 * len(second['provider_calls']))

    def test_missing_follow_up_does_not_claim_completion(self):
        class NoFollowUp(ScriptedModel):
            def complete(self, stage, *args, **kwargs):
                if stage == 'reflect':
                    return Completion({'open_questions': [], 'follow_up_queries': [], 'done': True}, [], [], {})
                return super().complete(stage, *args, **kwargs)
        r = ResearchAgent(NoFollowUp(), search=fake_search, fetch=fake_fetch).run('Question')
        self.assertEqual(r['status'], 'partial')
        self.assertEqual(r['errors'][-1]['stage'], 'reflect')

    def test_two_rounds_follow_gap_then_reverify(self):
        model=ScriptedModel()
        agent=ResearchAgent(model,search=fake_search,fetch=fake_fetch)
        r=agent.run('Do MCP tools require output schemas?')
        self.assertEqual([s['round'] for s in r['searches']],[1,2])
        self.assertEqual(len(r['sources']),2)
        self.assertEqual(r['claims'][0]['id'],'R2C1')
        self.assertEqual(len([t for t in r['trace'] if t['stage']=='verify']),2)
        self.assertEqual(r['status'],'complete')
        self.assertEqual(r['model_calls'],8)

    def test_model_call_budget_stops_research(self):
        r=ResearchAgent(ScriptedModel(),budget=Budget(model_calls=3),search=fake_search,fetch=fake_fetch).run('Question')
        self.assertEqual(r['model_calls'],3)
        self.assertEqual(r['status'],'partial')
        self.assertTrue(r['errors'])

    def test_unreadable_results_never_become_evidence(self):
        def fail(*args):raise ValueError('Source unavailable')
        r=ResearchAgent(ScriptedModel(),search=fake_search,fetch=fail).run('Question')
        self.assertFalse(r['claims'])
        self.assertFalse(r['sources'])
        self.assertEqual(r['status'],'partial')

    def test_failed_verifier_does_not_publish_draft(self):
        class BadVerifier:
            calls=[]
            def complete(self,*a,**k):raise ModelError('Verifier unavailable')
        r=ResearchAgent(ScriptedModel(),BadVerifier(),search=fake_search,fetch=fake_fetch).run('Question')
        self.assertFalse(r['claims'])
        self.assertEqual(r['status'],'partial')

    def test_public_report_excludes_full_source_snapshots(self):
        agent=ResearchAgent(ScriptedModel(),search=fake_search,fetch=fake_fetch)
        r=agent.run('<script>alert(1)</script>')
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'public'; private=Path(tmp)/'private'
            snapshot=write_agent_report(r,out,agent.documents,private)
            self.assertTrue(snapshot.is_file())
            self.assertNotIn(TEXT,(out/'report.json').read_text())
            self.assertNotIn('<script>alert(1)</script>',(out/'index.html').read_text())
            self.assertIn('follow', (out/'index.html').read_text())
            self.assertEqual({p.name for p in out.iterdir()},{'index.html','report.json','report.md','report.css','report.js'})


if __name__=='__main__':
    unittest.main()
