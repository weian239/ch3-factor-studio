"""Native-widget tests run offscreen, without controlling the user's desktop."""
import copy
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PySide6.QtWidgets import QApplication
from native_ui import MainWindow,CsvDialog,select
from paths import RESOURCE_ROOT
from ai_analysis import build_evidence
from reports import csv_text,report_html


class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([]);cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        parent=RESOURCE_ROOT/'workspace/native-tests';parent.mkdir(parents=True,exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=parent);self.env=patch.dict(os.environ,{'CH3_WORKSPACE':self.tmp.name});self.env.start()
        self.window=MainWindow(auto_run=False);self.window.calculate_sync()

    def tearDown(self):
        self.window.close();self.app.processEvents();self.env.stop();self.tmp.cleanup()

    def wait_until(self,predicate,seconds=8):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            self.app.processEvents()
            if predicate():return
            time.sleep(.01)
        self.fail('Native async operation did not complete')

    def test_native_views_tables_and_scenarios(self):
        w=self.window
        self.assertEqual(w.tabs.count(),5);self.assertEqual(w.monthly_table.rowCount(),72);self.assertEqual(w.rolling_table.rowCount(),37)
        expected=next(t['estimate'] for t in w.result['stats']['terms'] if t['name']=='SMB')*(-.05)
        self.assertAlmostEqual(w.render_scenario(),expected,places=13)
        w.show();w.tabs.setCurrentIndex(4);self.app.processEvents();self.assertFalse(w.analysis_panel.isVisible());self.assertFalse(w.metric_widget.isVisible())
        w.tabs.setCurrentIndex(0);self.app.processEvents();self.assertTrue(w.analysis_panel.isVisible())

    def test_factor_and_strategy_import_through_native_dialogs(self):
        factors=CsvDialog('factor',self.window);factors.load_path(RESOURCE_ROOT/'data/factors.csv');factors.accept_data();self.assertEqual(factors.payload['kind'],'user')
        data=CsvDialog('strategy',self.window);data.load_path(RESOURCE_ROOT/'data/strategy_example.csv');data.accept_data();self.assertEqual(len(data.payload['strategies']),3)
        self.window.add_uploaded(data.payload,'合成导入测试');r=self.window.calculate_sync();self.assertEqual(r['n'],72);self.assertEqual(r['factor_metadata']['kind'],'user')
        self.window.restore();self.window.calculate_sync();self.assertEqual(self.window.result['factor_metadata']['kind'],'synthetic')

    def test_async_settings_invalidate_older_regression(self):
        import native_ui
        original=native_ui.analyse
        def delayed(body):
            if body['strategy']=='demo_variant':time.sleep(.2)
            return original(body)
        with patch('native_ui.analyse',side_effect=delayed):
            self.window.run_analysis();select(self.window.strategy_box,'demo_small');select(self.window.mode_box,'strategy')
            self.wait_until(lambda:not self.window.dirty and self.window.result['strategy']=='demo_small' and self.window.result['mode']=='strategy')
        self.assertTrue(self.window.local_ai.isEnabled())

    def test_model_review_rendering_and_evidence_invalidation(self):
        w=self.window;w.consent.setChecked(True)
        def fake(body):
            packet=build_evidence(body)
            report=dict(summary='模拟模型评审：需要继续验证。',observations=[dict(title='收益解释',text='这只是合成演示，不能据此判断真实业绩。',kind='interpretation',evidence_ids=['sample'])],
                        next_experiment=packet['evidence']['next_experiment'],limitations=['模型解释仍需复核。'])
            return packet|dict(engine='language_model',model='fake-native-test-only',report=report)
        with patch('native_ui.model_status',return_value={'configured':True}),patch('native_ui.ask_model',side_effect=fake) as call:
            w.run_ai(True);self.wait_until(lambda:not w.ai_busy)
            self.assertEqual(call.call_count,1);self.assertEqual(w.ai_packet['engine'],'language_model');self.assertIn('模拟模型评审',w.ai_view.toPlainText())
        w.question.setPlainText('改用另一个问题');self.assertIsNone(w.ai_packet);self.assertIn('已变化',w.ai_view.toPlainText())

    def test_model_failure_retains_local_diagnosis(self):
        w=self.window;w.consent.setChecked(True)
        with patch('native_ui.model_status',return_value={'configured':True}),patch('native_ui.ask_model',side_effect=ValueError('模拟账户余额不足')):
            w.run_ai(True);self.wait_until(lambda:not w.ai_busy)
        self.assertEqual(w.ai_packet['engine'],'local_evidence_rules');self.assertIn('余额不足',w.ai_status.text());self.assertTrue(w.local_ai.isEnabled())

    def test_native_exports_and_untrusted_text_escaping(self):
        w=self.window;w.diagnose_sync()
        for kind,ext in [('html','html'),('coefficients','csv'),('monthly','csv'),('rolling','csv'),('ai','json')]:
            path=Path(self.tmp.name)/('report-'+kind+'.'+ext);w.write_export(kind,path);self.assertGreater(path.stat().st_size,20)
        exported=json.loads((Path(self.tmp.name)/'report-ai.json').read_text(encoding='utf-8'));self.assertNotIn('api_key',exported)
        text=report_html(w.result,{w.result['strategy']:'<script>bad</script>'},'<img src=x>',w.analysis_input)
        self.assertNotIn('<script>',text);self.assertIn('&lt;script&gt;',text)
        self.assertIn("'=",csv_text([{'name':'=BAD()'}]))

    def test_invalid_analysis_clears_old_results(self):
        w=self.window;w.start.setText('not-a-month');w.run_analysis();self.wait_until(lambda:w.run_button.isEnabled())
        self.assertIsNone(w.result);self.assertEqual(w.monthly_table.rowCount(),0);self.assertFalse(w.local_ai.isEnabled())


if __name__=='__main__':unittest.main()
