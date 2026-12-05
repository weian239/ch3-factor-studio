import copy
from http.server import ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import numpy as np
import pandas as pd
from engine import analyse, convert_upload
from factor_store import import_factors, restore_demo, factor_status
from paths import RESOURCE_ROOT
from server import Handler
from ai_analysis import build_evidence, validate_report, configure, model_status, CONFIG

DEMO=json.loads((RESOURCE_ROOT/'data/demo.json').read_text(encoding='utf-8'))


def payload(**changes):
    result=dict(rows=copy.deepcopy(DEMO['datasets'][0]['rows']),dataset_id='synthetic-demo',
                strategy='demo_variant',benchmark='demo_original',mode='difference',lags=3,window=36)
    result.update(changes)
    return result


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        parent=RESOURCE_ROOT/'workspace/test-scratch';parent.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=parent)
        self.env=patch.dict(os.environ,{'CH3_WORKSPACE':self.tmp.name});self.env.start()
    def tearDown(self):
        self.env.stop();self.tmp.cleanup()


class AttributionTests(WorkspaceTest):
    def test_independent_ols_and_bartlett_hac(self):
        r=analyse(payload()); factors=pd.read_csv(RESOURCE_ROOT/'data/factors.csv')
        rows=pd.DataFrame(payload()['rows']).pivot(index='date',columns='strategy',values='return')
        x=np.column_stack([np.ones(len(factors)),factors[['MKT','SMB','VMG']].to_numpy()])
        y=(rows.demo_variant-rows.demo_original).to_numpy()
        beta=np.linalg.lstsq(x,y,rcond=None)[0]; residual=y-x@beta
        scores=x*residual[:,None]; meat=scores.T@scores
        for lag in range(1,4):
            gamma=scores[lag:].T@scores[:-lag];meat+=(1-lag/4)*(gamma+gamma.T)
        inverse=np.linalg.inv(x.T@x);se=np.sqrt(np.diag(inverse@meat@inverse))
        np.testing.assert_allclose([t['estimate'] for t in r['stats']['terms']],beta,atol=1e-12)
        np.testing.assert_allclose([t['se'] for t in r['stats']['terms']],se,atol=1e-12)
        for t,b,s in zip(r['stats']['terms'],beta,se):
            self.assertAlmostEqual(t['p'],math.erfc(abs(b/s)/math.sqrt(2)),places=11)

    def test_accounting_and_no_double_rf(self):
        r=analyse(payload())
        self.assertEqual(r['n'],72);self.assertEqual(len(r['rolling']),37)
        for m in r['monthly']:
            self.assertAlmostEqual(m['actual'],m['strategy_return']-m['benchmark_return'],places=14)
            self.assertAlmostEqual(m['actual'],sum(m[f] for f in ['MKT','SMB','VMG','alpha','residual']),places=14)
        self.assertAlmostEqual(r['mean']['actual'],sum(r['mean'][f] for f in ['MKT','SMB','VMG','alpha']),places=14)
        own=analyse(payload(mode='strategy'))
        for m in own['monthly']:self.assertAlmostEqual(m['actual'],m['strategy_return']-m['rf'],places=14)
        self.assertEqual(own['factor_metadata']['kind'],'synthetic')

    def test_rolling_and_invalid_samples(self):
        r=analyse(payload(window=60));self.assertEqual(len(r['rolling']),13)
        b=payload();b['rows'].append(copy.deepcopy(b['rows'][0]))
        with self.assertRaisesRegex(ValueError,'重复'):analyse(b)
        b=payload();b['rows']=[x for x in b['rows'] if not(x['strategy']=='demo_variant' and x['date']=='2022-01')]
        with self.assertRaisesRegex(ValueError,'缺口'):analyse(b)
        with self.assertRaises(ValueError):analyse(payload(lags=7))


class ImportTests(WorkspaceTest):
    def test_return_units_and_nav(self):
        def convert(text,**kw):return convert_upload(dict(text=text,mapping={'date':'date','value':'value'},**kw))
        a=convert('date,value\n2025-01,1%\n2025-02,-2%\n')
        b=convert('date,value\n2025-01,1\n2025-02,-2\n',unit='percent')
        self.assertEqual(a['rows'],b['rows'])
        nav=convert('date,value\n2024-12,100\n2025-01,110\n2025-02,99\n',kind='nav')
        np.testing.assert_allclose([x['return'] for x in nav['rows']],[.1,-.1])
        with self.assertRaisesRegex(ValueError,'缺月'):convert('date,value\n2024-12,100\n2025-02,110\n',kind='nav')

    def test_daily_compounding(self):
        r=convert_upload(dict(text='date,value\n2025-01-30,.1\n2025-01-31,-.1\n2025-02-03,.05\n',mapping={'date':'date','value':'value'},frequency='daily'))
        self.assertEqual(len(r['rows']),1);self.assertAlmostEqual(r['rows'][0]['return'],-.01)

    def test_factor_import_persistence_and_restore_keeps_files(self):
        text=(RESOURCE_ROOT/'data/factors.csv').read_text()
        s=import_factors(dict(text=text,name='Unit test factors'))
        self.assertEqual(s['kind'],'user');self.assertEqual(s['months'],72)
        self.assertEqual(factor_status()['sha256'],s['sha256'])
        with self.assertRaisesRegex(ValueError,'合成策略'):analyse(payload())
        own=analyse(payload(dataset_id='upload-example'));self.assertEqual(own['factor_metadata']['kind'],'user')
        files=list(Path(self.tmp.name).glob('factors_*.csv'));self.assertEqual(len(files),1)
        self.assertEqual(restore_demo()['kind'],'synthetic');self.assertTrue(files[0].exists())

    def test_factor_units_missing_months_and_duplicate_mapping(self):
        frame=pd.read_csv(RESOURCE_ROOT/'data/factors.csv');frame[['MKT','SMB','VMG','rf']]*=100
        frame['date']=frame.date.str.replace('-','',regex=False)
        import_factors(dict(text=frame.to_csv(index=False),unit='percent'))
        r=analyse(payload(dataset_id='upload-example'))
        restore_demo();q=analyse(payload())
        np.testing.assert_allclose([x['estimate'] for x in r['stats']['terms']],[x['estimate'] for x in q['stats']['terms']],atol=1e-12)
        with self.assertRaisesRegex(ValueError,'缺月'):import_factors(dict(text=frame.drop(index=8).to_csv(index=False)))
        mapping={k:'date' for k in ['date','MKT','SMB','VMG','rf']}
        with self.assertRaisesRegex(ValueError,'不同列'):import_factors(dict(text=frame.to_csv(index=False),mapping=mapping))


class AssistantTests(WorkspaceTest):
    def test_evidence_reference_and_high_exposure(self):
        packet=build_evidence(dict(analysis=payload(strategy='demo_small',mode='strategy'),dataset_id='synthetic-demo'))
        e=packet['evidence'];self.assertTrue(e['dataset_verified'])
        smb=next(x for x in e['exposures'] if x['factor']=='SMB')
        self.assertTrue(smb['above_reference']);self.assertLess(smb['scenario_contribution'],0)
        self.assertTrue(any('合成' in x for x in e['limitations']))
        self.assertNotIn('"rows"',json.dumps(e));self.assertNotIn('"api_key"',json.dumps(e))
        self.assertEqual(packet['evidence_hash'],build_evidence(dict(analysis=payload(strategy='demo_small',mode='strategy'),dataset_id='synthetic-demo'))['evidence_hash'])

    def test_forged_dataset_does_not_match(self):
        b=payload();b['rows'][72]['return']+=.01
        e=build_evidence(dict(analysis=b,dataset_id='synthetic-demo'))['evidence']
        self.assertFalse(e['dataset_verified'])

    def test_model_output_requires_existing_evidence_and_no_new_digits(self):
        e=build_evidence(dict(analysis=payload(),dataset_id='synthetic-demo'))['evidence']
        report=dict(summary='应继续验证。',observations=[dict(title='历史证据',text='合成演示不能代表真实业绩。',kind='interpretation',evidence_ids=['factors'])],
                    next_experiment=dict(question='是否改善？',change='固定规则。',hold_fixed='保持成本不变。',acceptance='比较共同月份。',fail_if='风险超出目标。',evidence_ids=['sample']),limitations=['未来仍需验证。'])
        self.assertTrue(validate_report(json.dumps(report),e))
        report['observations'][0]['evidence_ids']=['fake']
        with self.assertRaisesRegex(ValueError,'不存在'):validate_report(json.dumps(report),e)
        report['summary']='收益99%'
        with self.assertRaisesRegex(ValueError,'数字'):validate_report(json.dumps(report),e)

    def test_endpoint_and_credential_handling(self):
        old=dict(CONFIG)
        try:
            configure(dict(provider='local',base_url='http://127.0.0.1:11434/v1',model='local-test',api_key='fake-unit-test'))
            self.assertNotIn('fake-unit-test',json.dumps(model_status()))
            for base in ['http://example.com','https://x:y@example.com','https://example.com?q=secret']:
                with self.assertRaises(ValueError):configure(dict(provider='compatible',base_url=base,model='x',api_key='fake'))
            configure({'clear':True});self.assertFalse(model_status()['has_key'])
        finally:CONFIG.clear();CONFIG.update(old)


class HttpTests(WorkspaceTest):
    def setUp(self):
        super().setUp();self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.base=f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();super().tearDown()
    def test_assets_and_evidence_http(self):
        for path in ['/','/app.js','/ai.js','/factors.js','/style.css','/api/health','/api/demo','/api/factors/status','/api/ai/status']:
            self.assertEqual(urlopen(self.base+path).status,200)
        req=Request(self.base+'/api/ai/evidence',data=json.dumps(dict(analysis=payload(),dataset_id='synthetic-demo')).encode(),headers={'Content-Type':'application/json'})
        self.assertEqual(json.load(urlopen(req))['engine'],'local_evidence_rules')
    def test_origin_and_host_protection(self):
        req=Request(self.base+'/api/ai/config',data=b'{}',headers={'Origin':'https://example.com'})
        with self.assertRaises(HTTPError) as c:urlopen(req)
        self.assertEqual(c.exception.code,403)
        req=Request(self.base+'/api/health',headers={'Host':'example.com'})
        with self.assertRaises(HTTPError) as c:urlopen(req)
        self.assertEqual(c.exception.code,403)


if __name__=='__main__':unittest.main()
