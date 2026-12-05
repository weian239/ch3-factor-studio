"""Native application entry point. No browser or HTTP server."""
import argparse
import json
import os
from pathlib import Path
import sys


def self_test(output):
    """Render native widgets offscreen and assert no browser/server is used."""
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from unittest.mock import patch
    import socket
    from PySide6.QtWidgets import QApplication
    from native_ui import MainWindow
    from paths import VERSION
    app=QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    window=MainWindow(auto_run=False);window.resize(1330,930)
    path=Path(output).resolve();path.parent.mkdir(parents=True,exist_ok=True)
    with patch.object(socket.socket,'bind',side_effect=AssertionError('Native app must not listen on a socket')):
        result=window.calculate_sync();assert result['n']==72 and len(result['rolling'])==37
        evidence=window.diagnose_sync();assert evidence['engine']=='local_evidence_rules'
        assert window.tabs.count()==5 and window.monthly_table.rowCount()==72
        assert window.render_scenario() is not None
        for index in range(5):
            window.tabs.setCurrentIndex(index);window.show();app.processEvents()
            assert window.grab().save(str(path.parent/f'native-tab-{index}.png'))
        window.write_export('html',path.parent/'native-report.html')
        window.write_export('coefficients',path.parent/'native-coefficients.csv')
        window.write_export('ai',path.parent/'native-ai.json')
    assert 'webbrowser' not in sys.modules and 'http.server' not in sys.modules
    status=dict(result='PASS',version=VERSION,interface='native Qt Widgets / QPainter',
                native_tabs=5,months=result['n'],rolling_windows=len(result['rolling']),
                factor_kind=result['factor_metadata']['kind'],ai_evidence_facts=len(evidence['evidence']['facts']),
                browser_launched=False,http_server_started=False,real_model_call=False)
    path.write_text(json.dumps(status,indent=2),encoding='utf-8')
    window.close();app.processEvents();return status


def main():
    parser=argparse.ArgumentParser(description='CH3 Factor Studio native desktop attribution')
    parser.add_argument('--workspace',type=Path)
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--self-test-output',default='self-test.json')
    args=parser.parse_args()
    if args.workspace:os.environ['CH3_WORKSPACE']=str(args.workspace.resolve())
    if args.self_test:
        result=self_test(args.self_test_output)
        if sys.stdout:print(json.dumps(result))
        return
    from PySide6.QtWidgets import QApplication
    from native_ui import MainWindow
    app=QApplication(sys.argv[:1]);app.setApplicationName('CH3 Factor Studio')
    window=MainWindow()
    screen=app.primaryScreen()
    if screen:
        available=screen.availableGeometry()
        window.setMinimumSize(min(1030,max(700,available.width()-40)),min(740,max(500,available.height()-60)))
        window.resize(min(1330,available.width()-40),min(930,available.height()-60))
    window.show();sys.exit(app.exec())


if __name__=='__main__':main()
