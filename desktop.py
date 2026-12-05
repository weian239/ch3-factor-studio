"""Portable desktop controller and headless launch for CH3 Factor Studio."""
import argparse
import json
import os
from pathlib import Path
import threading
import webbrowser


def self_test(output):
    from urllib.request import Request, urlopen
    from paths import RESOURCE_ROOT, VERSION
    from server import make_server
    demo=json.loads((RESOURCE_ROOT/'data/demo.json').read_text(encoding='utf-8'))
    server=make_server(0)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    base=f'http://127.0.0.1:{server.server_port}'
    try:
        health=json.load(urlopen(base+'/api/health'))
        for asset in ('/','/app.js','/ai.js','/factors.js','/style.css'):
            assert urlopen(base+asset).status==200
        body=dict(rows=demo['datasets'][0]['rows'],dataset_id='synthetic-demo',strategy='demo_variant',benchmark='demo_original',mode='difference',lags=3,window=36)
        request=Request(base+'/api/analyse',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
        result=json.load(urlopen(request))
        assert result['n']==72 and len(result['rolling'])==37
        request=Request(base+'/api/ai/evidence',data=json.dumps({'analysis':body,'dataset_id':'synthetic-demo'}).encode(),headers={'Content-Type':'application/json'})
        evidence=json.load(urlopen(request))
        assert evidence['engine']=='local_evidence_rules'
        tk_runtime='not_applicable'
        if os.name=='nt':
            import tkinter as tk
            from tkinter import ttk
            view=tk.Tk();view.withdraw()
            ttk.Button(view,text='Runtime check').pack()
            view.update_idletasks();view.destroy();tk_runtime='passed'
        status=dict(result='PASS',version=VERSION,months=result['n'],factor_kind=result['factor_metadata']['kind'],
                    assets=5,health=health['status'],ai_evidence_facts=len(evidence['evidence']['facts']),tk_runtime=tk_runtime,real_model_call=False)
        Path(output).write_text(json.dumps(status,indent=2),encoding='utf-8')
        return status
    finally:
        server.shutdown();server.server_close();worker.join()


def main():
    parser=argparse.ArgumentParser(description='CH3 Factor Studio — local strategy attribution')
    parser.add_argument('--port',type=int,default=8768)
    parser.add_argument('--workspace',type=Path)
    parser.add_argument('--headless',action='store_true')
    parser.add_argument('--no-browser',action='store_true')
    parser.add_argument('--self-test',action='store_true')
    parser.add_argument('--self-test-output',default='self-test.json')
    args=parser.parse_args()
    if args.workspace:os.environ['CH3_WORKSPACE']=str(args.workspace.resolve())
    if args.self_test:
        result=self_test(args.self_test_output)
        if __import__('sys').stdout:print(json.dumps(result))
        return
    from paths import workspace,VERSION
    from server import make_server
    try:server=make_server(args.port)
    except OSError:
        if args.headless:raise
        server=make_server(0)
    url=f'http://127.0.0.1:{server.server_port}'
    if args.headless:
        if not args.no_browser:webbrowser.open(url)
        if __import__('sys').stdout:print(url,flush=True)
        try:server.serve_forever()
        except KeyboardInterrupt:pass
        finally:server.server_close()
        return
    import tkinter as tk
    from tkinter import ttk
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError,OSError):pass
    root=tk.Tk();root.title('CH3 Factor Studio · 因子归因研究台')
    root.geometry('660x380');root.minsize(600,340)
    root.configure(bg='#f4f6fa')
    style=ttk.Style();style.configure('TButton',font=('Microsoft YaHei UI',11),padding=9)
    tk.Label(root,text='CH·3  因子归因研究台',font=('Microsoft YaHei UI',21,'bold'),fg='#263b5e',bg='#f4f6fa').pack(anchor='w',padx=28,pady=(25,8))
    tk.Label(root,text=f'Factor Studio {VERSION}  ·  本机计算  ·  DeepSeek可选评审',font=('Microsoft YaHei UI',11),fg='#64748b',bg='#f4f6fa').pack(anchor='w',padx=30)
    tk.Label(root,text='服务已启动：'+url+'\n\n点击“打开研究台”使用收益归因、风格情景及AI助手。\n内置数据为合成演示；真实研究请导入自有收益和因子。',justify='left',font=('Microsoft YaHei UI',11),fg='#334155',bg='#f4f6fa').pack(anchor='w',padx=30,pady=20)
    panel=ttk.Frame(root);panel.pack(anchor='w',padx=30)
    ttk.Button(panel,text='打开研究台',command=lambda:webbrowser.open(url)).pack(side='left',padx=(0,12))
    def close():
        server.shutdown();server.server_close();root.destroy()
    ttk.Button(panel,text='关闭软件',command=close).pack(side='left')
    tk.Label(root,text='本机工作目录：'+str(workspace()),font=('Microsoft YaHei UI',9),fg='#6b7b92',bg='#f4f6fa',wraplength=600,justify='left').pack(anchor='w',padx=30,pady=20)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    root.protocol('WM_DELETE_WINDOW',close)
    if not args.no_browser:root.after(300,lambda:webbrowser.open(url))
    root.mainloop()


if __name__=='__main__':main()
