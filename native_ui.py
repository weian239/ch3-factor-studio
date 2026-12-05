"""Native desktop interface. Direct Python calls; no web server or web engine."""
import copy
import json
from pathlib import Path
import threading
import os

from PySide6.QtCore import Qt, QObject, Signal, QTimer
from PySide6.QtGui import QAction, QFont, QKeySequence, QFontDatabase
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,
    QLabel,QPushButton,QComboBox,QLineEdit,QTabWidget,QGroupBox,QTableWidget,QTableWidgetItem,
    QHeaderView,QAbstractItemView,QScrollArea,QTextBrowser,QTextEdit,QDoubleSpinBox,QCheckBox,
    QDialog,QDialogButtonBox,QFormLayout,QFileDialog,QMenu,QSplitter)

from engine import analyse,convert_upload,preview
from factor_store import factor_status,import_factors,restore_demo
from ai_analysis import build_evidence,ask_model,configure,model_status,GOALS
from native_charts import NativeChart
from reports import csv_text,report_html,ai_report_html
from paths import RESOURCE_ROOT,VERSION


STYLE='''
QMainWindow,QDialog{background:#f3f5f9;color:#293e58} QWidget{font-family:"Microsoft YaHei UI";font-size:13px;color:#334963}
QFrame#header{background:#13243c;border-radius:8px} QLabel#brand{font-size:24px;font-weight:600;color:#f2f5fc;padding:12px}
QPushButton{background:white;border:1px solid #ced7e6;border-radius:5px;padding:8px 13px;min-height:19px} QPushButton:hover{background:#edf2ff}
QPushButton#primary{background:#4d68d8;color:white;border-color:#4d68d8} QPushButton:disabled{color:#a6afbe;background:#e9edf3}
QGroupBox{background:white;border:1px solid #dfe5ef;border-radius:7px;margin-top:13px;padding:16px 10px 10px;font-weight:500}
QGroupBox::title{subcontrol-origin:margin;left:15px;padding:0 5px;background:#f3f5f9}
QComboBox,QLineEdit,QDoubleSpinBox,QTextEdit{background:white;border:1px solid #d4ddeb;border-radius:4px;padding:5px;min-height:22px}
QLabel#metric{background:white;border:1px solid #dfe5ef;border-radius:7px;padding:12px;min-height:78px;font-size:14px}
QLabel#notice{background:#fff9eb;border:1px solid #efdfb8;border-radius:5px;padding:9px;color:#826323}
QTabWidget::pane{border:1px solid #dbe2ef;background:white;border-radius:6px} QTabBar::tab{padding:11px 22px;background:#e9eef7;border:0;margin-right:3px}
QTabBar::tab:selected{background:white;color:#3f60c2;font-weight:600} QTableWidget{background:white;gridline-color:#e8edf4;border:0;alternate-background-color:#f7f9fc;selection-background-color:#e0e9ff;selection-color:#263e69}
QHeaderView::section{background:#f0f4fa;color:#596c85;padding:8px;border:0;border-bottom:1px solid #dde4ef}
QTextBrowser{background:white;border:0;padding:14px} QCheckBox{spacing:8px} QScrollArea{border:0;background:white}
'''


def ensure_native_fonts():
    # Offscreen Windows Qt has no default font database. Register OS fonts only;
    # these proprietary system fonts are never copied into a distribution.
    if os.name=='nt' and not QFontDatabase.families():
        for filename in ('msyh.ttc','segoeui.ttf'):
            path=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/filename
            if path.exists():QFontDatabase.addApplicationFont(str(path))
    if os.name=='nt':QApplication.instance().setFont(QFont('Microsoft YaHei UI',10))


def combo(items):
    box=QComboBox()
    for value,label in items:box.addItem(label,value)
    return box


def select(box,value):
    index=box.findData(value)
    if index>=0:box.setCurrentIndex(index)


def button(text,fn,primary=False):
    b=QPushButton(text);b.clicked.connect(fn)
    if primary:b.setObjectName('primary')
    return b


def group(title,layout):
    box=QGroupBox(title);box.setLayout(layout);return box


def label(text,wrap=True):
    view=QLabel(text);view.setWordWrap(wrap);view.setTextFormat(Qt.TextFormat.PlainText);return view


class NumberItem(QTableWidgetItem):
    def __init__(self,text,value=None):
        super().__init__(str(text));self.sort_value=value
    def __lt__(self,other):
        if self.sort_value is not None and getattr(other,'sort_value',None) is not None:
            return self.sort_value<other.sort_value
        return super().__lt__(other)


def table():
    t=QTableWidget();t.setAlternatingRowColors(True);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectItems)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True);t.verticalHeader().setVisible(False)
    copy_action=QAction('复制所选单元格',t);copy_action.setShortcut(QKeySequence.StandardKey.Copy)
    def copy_cells():
        selected=t.selectedIndexes()
        if not selected:return
        rows=sorted({x.row() for x in selected});cols=sorted({x.column() for x in selected});chosen={(x.row(),x.column()) for x in selected}
        QApplication.clipboard().setText('\n'.join('\t'.join(t.item(r,c).text() if (r,c) in chosen and t.item(r,c) else '' for c in cols) for r in rows))
    copy_action.triggered.connect(copy_cells);t.addAction(copy_action);t.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
    return t


def fill_table(view,headers,rows):
    view.setSortingEnabled(False);view.clear();view.setColumnCount(len(headers));view.setHorizontalHeaderLabels(headers);view.setRowCount(len(rows))
    for i,row in enumerate(rows):
        for j,value in enumerate(row):
            if isinstance(value,tuple):text,sort_value=value
            else:text,sort_value=value,None
            item=NumberItem(text,sort_value)
            if j:item.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
            view.setItem(i,j,item)
    view.setSortingEnabled(True)


def percent(v,digits=6):return (f'{v*100:+.{digits}f}%',v)
def number(v,digits=4):return (f'{v:.{digits}f}',v)


class CsvDialog(QDialog):
    def __init__(self,kind,parent=None):
        super().__init__(parent);self.kind=kind;self.text='';self.payload=None
        self.setWindowTitle('导入因子数据' if kind=='factor' else '导入策略收益或净值');self.resize(820,660)
        layout=QVBoxLayout(self);layout.addWidget(label('数据在本机处理。请确认来源授权、收益单位和日期口径。因子会保存在workspace；策略收益仅在内存中使用。'))
        top=QHBoxLayout();self.filename=label('尚未选择CSV');top.addWidget(self.filename,1);top.addWidget(button('选择CSV文件',self.choose));layout.addLayout(top)
        self.form=QFormLayout();self.fields={};self.unit=combo([('decimal','小数（0.01=1%）'),('percent','百分数（1=1%）')])
        names=[('date','日期'),('MKT','MKT'),('SMB','SMB'),('VMG','VMG'),('rf','rf')] if kind=='factor' else [('date','日期'),('value','收益或净值'),('strategy','策略名称（可选）'),('benchmark','基准收益（可选）')]
        for key,title in names:self.fields[key]=QComboBox();self.form.addRow(title,self.fields[key])
        self.form.addRow('收益单位',self.unit);self.name=QLineEdit();self.form.addRow('来源说明' if kind=='factor' else '单条策略名称',self.name)
        if kind!='factor':
            self.data_kind=combo([('return','收益率'),('nav','净值')]);self.frequency=combo([('monthly','每月一行'),('daily','每天一行')]);self.exclude=QCheckBox('日频末月未到自然月末时排除该月');self.exclude.setChecked(True)
            self.form.addRow('数据类型',self.data_kind);self.form.addRow('频率',self.frequency);self.form.addRow(self.exclude)
        layout.addLayout(self.form);self.preview=table();self.preview.setMaximumHeight(180);layout.addWidget(self.preview,1)
        self.error=label('');self.error.setStyleSheet('color:#b34c44');layout.addWidget(self.error)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);self.buttons.accepted.connect(self.accept_data);self.buttons.rejected.connect(self.reject)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText('验证并导入');self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('取消');layout.addWidget(self.buttons)

    def choose(self):
        path,_=QFileDialog.getOpenFileName(self,'选择CSV文件','','CSV files (*.csv *.txt);;All files (*)')
        if path:self.load_path(path)

    def load_path(self,path):
        try:
            file=Path(path)
            if file.stat().st_size>10_000_000:raise ValueError('文件不能超过10MB。')
            raw=file.read_bytes()
            try:self.text=raw.decode('utf-8-sig')
            except UnicodeDecodeError:self.text=raw.decode('gb18030')
            info=preview({'text':self.text});columns=info['columns'];self.filename.setText(file.name);self.name.setText(file.stem)
            aliases={'date':['date','month','日期','月份'],'value':['return','net_return','收益率','收益','nav','净值'],'strategy':['strategy','strategy_id','策略'],'benchmark':['benchmark_return','基准收益']}
            for key,box in self.fields.items():
                box.clear()
                if key in ('strategy','benchmark'):box.addItem('无','')
                for c in columns:box.addItem(c,c)
                candidates=aliases.get(key,[key]);match=next((c for c in columns if c.lower() in [a.lower() for a in candidates]),None)
                if match:select(box,match)
            fill_table(self.preview,columns,[[r.get(c,'') for c in columns] for r in info['rows']]);self.error.clear()
        except Exception as exc:self.error.setText(str(exc))

    def accept_data(self):
        try:
            common=dict(text=self.text,mapping={k:box.currentData() for k,box in self.fields.items()},unit=self.unit.currentData(),name=self.name.text())
            if self.kind=='factor':self.payload=import_factors(common)
            else:self.payload=convert_upload(common|dict(kind=self.data_kind.currentData(),frequency=self.frequency.currentData(),exclude_last=self.exclude.isChecked()))
            self.accept()
        except Exception as exc:self.error.setText(str(exc))


class ModelDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWindowTitle('模型连接设置');self.resize(650,440)
        current=model_status();layout=QVBoxLayout(self);layout.addWidget(label('密钥仅在本机进程内存保存，退出后清空。保存设置不会调用模型，也不表示余额或网络已经验证。'))
        form=QFormLayout();self.provider=combo([('deepseek','DeepSeek官方接口'),('compatible','其他兼容接口'),('local','本机模型')]);select(self.provider,current['provider'])
        self.url=QLineEdit(current['base_url']);self.model=QLineEdit(current['model']);self.key=QLineEdit();self.key.setEchoMode(QLineEdit.EchoMode.Password);self.key.setPlaceholderText('在本机填写；目的地不变时留空沿用内存密钥')
        self.json_mode=QCheckBox('请求JSON输出');self.json_mode.setChecked(current['json_mode'])
        for title,view in [('接口类型',self.provider),('基础地址',self.url),('模型名称',self.model),('API密钥',self.key)]:form.addRow(title,view)
        form.addRow(self.json_mode);layout.addLayout(form)
        layout.addWidget(label('基础地址不要包含/chat/completions；HTTP仅允许本机回环地址。模型调用可能计费。'))
        self.error=label('');self.error.setStyleSheet('color:#b34c44');layout.addWidget(self.error)
        actions=QHBoxLayout();actions.addWidget(button('保存连接',self.save,True));actions.addWidget(button('清除内存密钥',self.clear_key));actions.addWidget(button('取消',self.reject));layout.addLayout(actions)
        self.provider.currentIndexChanged.connect(self.preset)

    def preset(self):
        self.key.clear()
        if self.provider.currentData()=='deepseek':self.url.setText('https://api.deepseek.com');self.model.setText('deepseek-flash');self.json_mode.setChecked(True)
        elif self.provider.currentData()=='local':self.url.setText('http://127.0.0.1:11434/v1');self.model.clear()

    def clear_key(self):configure({'clear':True});self.key.clear();self.error.setText('内存密钥已清除。')
    def save(self):
        try:
            configure(dict(provider=self.provider.currentData(),base_url=self.url.text(),model=self.model.text(),api_key=self.key.text(),json_mode=self.json_mode.isChecked()));self.key.clear();self.accept()
        except Exception as exc:self.error.setText(str(exc))
    def done(self,result):self.key.clear();super().done(result)


class JobSignals(QObject):
    result=Signal(object)
    error=Signal(str)
    finished=Signal()


class MainWindow(QMainWindow):
    def __init__(self,auto_run=True):
        super().__init__();ensure_native_fonts();self.setWindowTitle(f'CH3 Factor Studio {VERSION} · 独立桌面版');self.resize(1330,930);self.setMinimumSize(1030,740)
        self.setStyleSheet(STYLE);self.guard=True;self.result=None;self.analysis_input=None;self.ai_packet=None;self.analysis_revision=0;self.ai_revision=0;self.jobs={};self.ai_busy=False;self.dirty=True
        self.demo=json.loads((RESOURCE_ROOT/'data/demo.json').read_text(encoding='utf-8'));self.datasets=self.demo['datasets'];self.labels=dict(self.demo['labels']);self.benchmarks=dict(self.demo['benchmarks'])
        root=QWidget();outer=QVBoxLayout(root);outer.setContentsMargins(20,15,20,15);outer.setSpacing(12)
        self.content_scroll=QScrollArea();self.content_scroll.setWidgetResizable(True);self.content_scroll.setWidget(root);self.setCentralWidget(self.content_scroll)
        header=QHBoxLayout();title=QLabel('CH·3  因子归因研究台');title.setObjectName('brand');title.setStyleSheet('background:#13243c;border-radius:7px');header.addWidget(title,1)
        header.addWidget(button('导入策略',self.import_strategy));header.addWidget(button('导入因子',self.import_factor));header.addWidget(button('恢复演示',self.restore))
        self.export_button=QPushButton('导出报告与数据');self.export_menu=QMenu(self);self.export_button.setMenu(self.export_menu);header.addWidget(self.export_button);outer.addLayout(header)
        for title,kind in [('完整HTML归因报告','html'),('当前回归CSV','coefficients'),('月度贡献CSV','monthly'),('滚动暴露CSV','rolling'),('AI分析JSON','ai')]:
            self.export_menu.addAction(title,lambda checked=False,k=kind:self.export(k))
        grid=QGridLayout();self.dataset_box=combo([(d['id'],d['name']) for d in self.datasets]);self.strategy_box=QComboBox();self.mode_box=combo([('strategy','策略自身 − 无风险利率'),('active','策略 − 基准'),('difference','新版 − 原版')]);self.base_box=QComboBox()
        for col,(name,box) in enumerate([('数据来源',self.dataset_box),('分析策略',self.strategy_box),('归因口径',self.mode_box),('对照 / 基准',self.base_box)]):grid.addWidget(label(name),0,col);grid.addWidget(box,1,col)
        self.start=QLineEdit();self.end=QLineEdit();self.start.setMaximumWidth(130);self.end.setMaximumWidth(130)
        bottom=QHBoxLayout();bottom.addWidget(label('月份',False));bottom.addWidget(self.start);bottom.addWidget(label('至',False));bottom.addWidget(self.end);bottom.addStretch()
        self.lags=combo([(i,str(i)) for i in (0,1,3,6)]);select(self.lags,3);bottom.addWidget(label('HAC阶数',False));bottom.addWidget(self.lags)
        self.run_button=button('运行归因',self.run_analysis,True);bottom.addWidget(self.run_button);grid.addLayout(bottom,2,0,1,4);self.analysis_panel=group('分析设置',grid);outer.addWidget(self.analysis_panel)
        self.source=label('');self.source.setStyleSheet('color:#7c6530;padding:2px');outer.addWidget(self.source)
        self.metrics=[];metric_row=QHBoxLayout()
        for _ in range(4):m=QLabel('等待分析');m.setObjectName('metric');m.setWordWrap(True);metric_row.addWidget(m,1);self.metrics.append(m)
        self.metric_widget=QWidget();self.metric_widget.setLayout(metric_row);outer.addWidget(self.metric_widget)
        self.notice=label('所有图表、表格、数据导入和AI结果都在本软件窗口中显示。');self.notice.setObjectName('notice');outer.addWidget(self.notice)
        self.tabs=QTabWidget();outer.addWidget(self.tabs,1);self.build_tabs()
        self.tabs.currentChanged.connect(self.toggle_context)
        self.status=label('本机计算 · 原生界面 · 未启动网页服务');outer.addWidget(self.status)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(250);self.timer.timeout.connect(self.run_analysis)
        self.dataset_box.currentIndexChanged.connect(self.choose_dataset);self.strategy_box.currentIndexChanged.connect(self.strategy_changed)
        for box in (self.mode_box,self.base_box,self.lags):box.currentIndexChanged.connect(self.schedule)
        self.start.editingFinished.connect(self.schedule);self.end.editingFinished.connect(self.schedule)
        self.choose_dataset();self.guard=False;self.refresh_source();self.refresh_model();self.buttons()
        if auto_run:QTimer.singleShot(0,self.run_analysis)

    def build_tabs(self):
        overview=QWidget();o=QVBoxLayout(overview);plots=QHBoxLayout();self.beta_chart=NativeChart('beta');self.mean_chart=NativeChart('mean')
        for title,chart in [('风格暴露与95%区间',self.beta_chart),('平均月度收益来源',self.mean_chart)]:lay=QVBoxLayout();lay.addWidget(chart);plots.addWidget(group(title,lay),1)
        o.addLayout(plots);self.monthly_chart=NativeChart('monthly');o.addWidget(self.monthly_chart)
        self.monthly_table=table();self.monthly_table.setMinimumHeight(250);o.addWidget(self.monthly_table)
        self.overview_scroll=QScrollArea();self.overview_scroll.setWidgetResizable(True);self.overview_scroll.setWidget(overview);self.tabs.addTab(self.overview_scroll,'收益归因')
        compare=QWidget();c=QVBoxLayout(compare);c.addWidget(label('所有策略使用当前分析完全相同的月份；主动/差值模式减同一个对照。R²不是盈利排名。'));self.compare_table=table();c.addWidget(self.compare_table);self.coefficient_table=table();c.addWidget(self.coefficient_table);self.tabs.addTab(compare,'策略对照')
        rolling=QWidget();r=QVBoxLayout(rolling);bar=QHBoxLayout();bar.addWidget(label('滚动窗口',False));self.window=combo([(12,'12个月'),(36,'36个月'),(60,'60个月')]);select(self.window,36);bar.addWidget(self.window);bar.addStretch();r.addLayout(bar);self.rolling_note=label('');r.addWidget(self.rolling_note);self.rolling_chart=NativeChart('rolling');r.addWidget(self.rolling_chart,1);self.rolling_table=table();r.addWidget(self.rolling_table,1);self.tabs.addTab(rolling,'滚动暴露');self.window.currentIndexChanged.connect(self.schedule)
        scenario=QWidget();s=QVBoxLayout(scenario);s.addWidget(label('设定三项因子的假设收益，只计算固定β的因子贡献，不包含Alpha及残差，不是策略总收益预测。'))
        form=QFormLayout();self.scenario_spins={}
        for f,title,default in [('MKT','市场 MKT',0),('SMB','规模 SMB',-5),('VMG','价值 VMG',0)]:
            spin=QDoubleSpinBox();spin.setRange(-20,20);spin.setDecimals(2);spin.setSingleStep(.5);spin.setSuffix('%');spin.setValue(default);spin.valueChanged.connect(self.render_scenario);self.scenario_spins[f]=spin;form.addRow(title,spin)
        s.addLayout(form);self.scenario_total=QLabel('—');self.scenario_total.setStyleSheet('font-size:38px;padding:20px;color:#3f5fa9');s.addWidget(self.scenario_total);self.scenario_table=table();s.addWidget(self.scenario_table,1);s.addStretch();self.tabs.addTab(scenario,'风险情景')
        ai=QWidget();a=QVBoxLayout(ai);head=QHBoxLayout();head.addWidget(label('证据先行：本机程序计算，模型负责解释。高暴露不等于策略差。'),1);head.addWidget(button('模型设置',self.model_settings));a.addLayout(head)
        self.ai_context=label('先在收益归因页面完成分析。');a.addWidget(self.ai_context)
        first=QHBoxLayout();first.addWidget(label('研究目标',False));self.goal=combo(list(GOALS.items()));first.addWidget(self.goal,1);self.model_label=label('');first.addWidget(self.model_label,2);a.addLayout(first)
        self.rule=QTextEdit();self.rule.setPlaceholderText('本次规则改动，例如：保持股票池和评分不变，加入持仓缓冲。');self.rule.setMaximumHeight(72)
        self.question=QTextEdit();self.question.setPlaceholderText('希望AI重点回答的问题，例如：新增收益是否与小盘暴露增加有关？');self.question.setMaximumHeight(62);a.addWidget(self.rule);a.addWidget(self.question)
        threshold_row=QHBoxLayout();threshold_row.addWidget(label('|β| 提醒线（非风险上限）',False));self.thresholds={}
        for f in ('MKT','SMB','VMG'):
            spin=QDoubleSpinBox();spin.setRange(.05,10);spin.setSingleStep(.05);spin.setDecimals(2);spin.setValue(.3);spin.valueChanged.connect(self.invalidate_ai);threshold_row.addWidget(label(f,False));threshold_row.addWidget(spin);self.thresholds[f]=spin
        a.addLayout(threshold_row);self.consent=QCheckBox('允许把当前统计摘要、规则说明和问题发送到所选模型接口（可能计费）');a.addWidget(self.consent)
        actions=QHBoxLayout();self.local_ai=button('生成本机证据诊断',lambda:self.run_ai(False));self.remote_ai=button('请AI评审',lambda:self.run_ai(True),True);actions.addWidget(self.local_ai);actions.addWidget(self.remote_ai);actions.addStretch();actions.addWidget(button('下载本次分析',lambda:self.export('ai')));a.addLayout(actions)
        self.ai_status=label('本机诊断无需密钥；模型评审需要设置自己的接口。');a.addWidget(self.ai_status);self.ai_view=QTextBrowser();self.ai_view.setOpenExternalLinks(False);self.ai_view.setOpenLinks(False);self.ai_view.anchorClicked.connect(lambda url:self.ai_view.scrollToAnchor(url.fragment()));a.addWidget(self.ai_view,1);self.tabs.addTab(ai,'AI研究助手')
        self.goal.currentIndexChanged.connect(self.invalidate_ai);self.rule.textChanged.connect(self.invalidate_ai);self.question.textChanged.connect(self.invalidate_ai)

    def toggle_context(self,index):
        self.analysis_panel.setVisible(index!=4);self.metric_widget.setVisible(index!=4)

    def dataset(self):return next(d for d in self.datasets if d['id']==self.dataset_box.currentData())
    def choose_dataset(self):
        was=self.guard;self.guard=True;d=self.dataset();self.rows=d['rows'];self.strategy_box.clear();self.base_box.clear();self.base_box.addItem('不设基准',None)
        all_ids=list(dict.fromkeys(r['strategy'] for r in self.rows))
        for sid in d.get('primary',all_ids):self.strategy_box.addItem(self.labels.get(sid,sid),sid)
        for sid in all_ids:self.base_box.addItem(self.labels.get(sid,sid),sid)
        defaults=d.get('defaults',{});select(self.strategy_box,defaults.get('strategy',self.strategy_box.currentData()));select(self.mode_box,defaults.get('mode','strategy'))
        select(self.base_box,defaults.get('benchmark',self.benchmarks.get(self.strategy_box.currentData())))
        dates=sorted(r['date'] for r in self.rows);self.start.setText(dates[0]);self.end.setText(dates[-1]);self.guard=was
        if not self.guard:self.schedule()

    def strategy_changed(self):
        if self.guard:return
        self.guard=True;sid=self.strategy_box.currentData()
        if sid in self.benchmarks:select(self.base_box,self.benchmarks[sid])
        elif self.base_box.currentData()==sid:select(self.base_box,None);select(self.mode_box,'strategy')
        self.guard=False;self.schedule()

    def schedule(self,*_):
        if self.guard:return
        self.analysis_revision+=1;self.dirty=True;self.invalidate_ai();self.buttons();self.status.setText('设置已变化，正在重新计算…');self.timer.start()

    def invalidate_ai(self,*_):
        self.ai_revision+=1;self.ai_packet=None
        if hasattr(self,'ai_view'):self.ai_view.setPlainText('分析条件已变化，请基于当前归因重新生成诊断。')

    def body(self):
        return dict(rows=copy.deepcopy(self.rows),dataset_id=self.dataset()['id'],strategy=self.strategy_box.currentData(),benchmark=self.base_box.currentData(),mode=self.mode_box.currentData(),start=self.start.text().strip(),end=self.end.text().strip(),lags=self.lags.currentData(),window=self.window.currentData(),compare_ids=self.dataset().get('primary'))

    def task(self,fn,success,failure):
        signals=JobSignals(self);key=id(signals);self.jobs[key]=signals
        signals.result.connect(success,Qt.ConnectionType.QueuedConnection);signals.error.connect(failure,Qt.ConnectionType.QueuedConnection)
        signals.finished.connect(lambda:self.jobs.pop(key,None),Qt.ConnectionType.QueuedConnection)
        def work():
            try:
                value=fn();signals.result.emit(value)
            except Exception as exc:
                try:signals.error.emit(str(exc))
                except RuntimeError:pass
            finally:
                try:signals.finished.emit()
                except RuntimeError:pass
        threading.Thread(target=work,daemon=True).start()

    def run_analysis(self,checked=False):
        self.timer.stop();self.analysis_revision+=1;rev=self.analysis_revision;self.dirty=True;self.invalidate_ai();self.buttons();self.run_button.setEnabled(False);self.status.setText('本机正在计算OLS与HAC…');body=self.body()
        def success(result):
            if rev!=self.analysis_revision:return
            self.analysis_input=body;self.render(result);self.run_button.setEnabled(True)
        def failure(text):
            if rev!=self.analysis_revision:return
            self.result=None;self.dirty=True;self.run_button.setEnabled(True)
            for chart in (self.beta_chart,self.mean_chart,self.monthly_chart,self.rolling_chart):chart.set_result(None)
            for metric in self.metrics:metric.setText('归因未完成')
            for view in (self.monthly_table,self.compare_table,self.coefficient_table,self.rolling_table):view.setRowCount(0)
            self.notice.setText(text);self.status.setText('归因未完成，请检查输入。');self.buttons()
        self.task(lambda:analyse(body),success,failure)

    def calculate_sync(self):
        self.timer.stop();self.analysis_input=self.body();self.render(analyse(self.analysis_input));return self.result

    def render(self,result):
        self.result=result;self.dirty=False;self.invalidate_ai();a=result['stats']['terms'][0]
        cards=[f"共同有效月份\n{result['n']}个月\n{result['start']} 至 {result['end']}",f"月度Alpha\n{a['estimate']*100:+.3f}%\n95%区间 [{a['low']*100:+.3f}%, {a['high']*100:+.3f}%]",f"调整后R²\n{result['stats']['adjusted_r2']:.1%}\n同月CAPM {result['capm']['adjusted_r2']:.1%}",f"Alpha原始p值\n{a['p']:.4f}\nHAC({result['lags']}) · 未校正多重比较"]
        for view,text in zip(self.metrics,cards):view.setText(text)
        self.ai_context.setText(self.labels.get(result['strategy'],result['strategy'])+('' if result['mode']=='strategy' else ' 相对 '+self.labels.get(result['benchmark'],result['benchmark']))+f" · {result['start']}至{result['end']} · {result['n']}个月。调整分析条件请返回收益归因页。")
        for chart in (self.beta_chart,self.mean_chart,self.monthly_chart,self.rolling_chart):chart.set_result(result)
        fill_table(self.monthly_table,['月份','实际分析收益','MKT贡献','SMB贡献','VMG贡献','Alpha','残差'],[[m['date'],*[percent(m[f]) for f in ('actual','MKT','SMB','VMG','alpha','residual')]] for m in result['monthly']])
        fill_table(self.compare_table,['策略','月份','市场β','规模β','价值β','月度Alpha','原始p值','调整后R²'],[[self.labels.get(x['strategy'],x['strategy']),number(x['n'],0),*[number(x[f]) for f in ('MKT','SMB','VMG')],percent(x['alpha']),number(x['alpha_p'],6),percent(x['adjusted_r2'],2)] for x in result['comparison']])
        fill_table(self.coefficient_table,['系数','估计','标准误','95%下限','95%上限','t值','原始p值'],[[t['name'],*[number(t[k],6) for k in ('estimate','se','low','high','t','p')]] for t in result['stats']['terms']])
        fill_table(self.rolling_table,['窗口起月','截至月份','市场β','规模β','价值β','月度Alpha','调整后R²'],[[m['start'],m['date'],*[number(m[f]) for f in ('MKT','SMB','VMG')],percent(m['alpha']),percent(m['adjusted_r2'],2)] for m in result['rolling']])
        count=len(result['rolling']);self.rolling_note.setText(f"{result['window']}个月窗口，共{count}个估计。"+('不足两个窗口，无法判断暴露随时间的变化。' if count<2 else '重叠窗口不是独立样本，变化需要继续核验。'))
        self.notice.setText('；'.join(result['warnings']) or '事后收益归因；高暴露不等于策略差，Alpha不等于稳定能力。')
        defaults=[1.2,1,1] if result['mode']=='strategy' else [.3,.3,.3]
        if getattr(self,'last_mode',None)!=result['mode']:
            for f,v in zip(('MKT','SMB','VMG'),defaults):self.thresholds[f].setValue(v)
            self.last_mode=result['mode']
        self.render_scenario();self.refresh_source();self.buttons();self.status.setText(f"已完成 · {result['n']}个共同月份 · 原生桌面计算，未启动网页服务")

    def render_scenario(self,*_):
        if not self.result:return
        rows=[];total=0
        for t in self.result['stats']['terms'][1:]:
            f=t['name'];hyp=self.scenario_spins[f].value()/100;value=t['estimate']*hyp;total+=value;rows.append([f,number(t['estimate']),percent(hyp,2),percent(value)])
        self.scenario_total.setText(f'{total*100:+.3f}%');fill_table(self.scenario_table,['因子','固定β','假设因子收益','估计贡献'],rows)
        return total

    def buttons(self):
        ready=self.result is not None and not self.dirty;self.export_button.setEnabled(ready)
        for b in (self.local_ai,self.remote_ai):b.setEnabled(ready and not self.ai_busy)

    def refresh_source(self):
        s=factor_status();kind='合成演示 · 不代表真实市场' if s['kind']=='synthetic' else '用户导入 · 软件不认证数据真实性'
        self.source.setText(f"{kind}  |  {s['name']}  |  {s['start']}至{s['end']}  |  SHA-256 {s['sha256'][:12]}")

    def import_strategy(self):
        dialog=CsvDialog('strategy',self)
        if dialog.exec()==QDialog.DialogCode.Accepted:self.add_uploaded(dialog.payload,dialog.name.text())

    def add_uploaded(self,payload,name):
        sid='upload-'+str(len(self.datasets));ids=[x for x in payload['strategies'] if x!='上传基准']
        self.datasets.append(dict(id=sid,name=name+' · 已导入',rows=payload['rows'],primary=ids,note='用户导入；费用与完整性由上传者确认。'+' '.join(payload.get('warnings',[]))))
        for key in payload['strategies']:
            self.labels[key]=key
            if '上传基准' in payload['strategies']:self.benchmarks[key]='上传基准'
        self.dataset_box.addItem(name+' · 已导入',sid);select(self.dataset_box,sid)

    def import_factor(self):
        dialog=CsvDialog('factor',self)
        if dialog.exec()==QDialog.DialogCode.Accepted:self.refresh_source();self.schedule()

    def restore(self):
        restore_demo();self.refresh_source();select(self.dataset_box,'synthetic-demo');self.choose_dataset()

    def refresh_model(self):
        s=model_status();self.model_label.setText(('已配置 · '+s['model'] if s['configured'] else '模型未配置 · 本机诊断可用')+'\n目的地：'+s['base_url'])

    def model_settings(self):
        dialog=ModelDialog(self);dialog.exec();self.refresh_model();self.consent.setChecked(False)

    def ai_body(self):
        if not self.result or self.dirty:raise ValueError('请先完成当前归因。')
        return dict(analysis=copy.deepcopy(self.analysis_input),dataset_id=self.dataset()['id'],goal=self.goal.currentData(),rule=self.rule.toPlainText(),question=self.question.toPlainText(),thresholds={f:v.value() for f,v in self.thresholds.items()},consent=self.consent.isChecked())

    def show_ai(self,packet):self.ai_packet=packet;self.ai_view.setHtml(ai_report_html(packet))

    def diagnose_sync(self):
        packet=build_evidence(self.ai_body());self.show_ai(packet);self.ai_status.setText('本机证据诊断完成，未调用大模型。');return packet

    def run_ai(self,remote=False):
        if self.ai_busy:return
        try:
            body=self.ai_body()
            if remote and not model_status()['configured']:self.model_settings();self.ai_status.setText('配置后请再次点击AI评审。');return
            if remote and not body['consent']:raise ValueError('请先勾选允许向所选接口发送当前摘要。')
        except Exception as exc:self.ai_status.setText(str(exc));return
        revision=self.ai_revision;self.ai_busy=True;self.buttons();self.ai_status.setText('正在本机重新核验当前输入…')
        def failed(text):
            self.ai_busy=False;self.buttons()
            if revision==self.ai_revision:self.ai_status.setText(text+' 已有本机诊断保留。')
        def model_done(packet):
            self.ai_busy=False;self.buttons()
            if revision==self.ai_revision:self.show_ai(packet);self.ai_status.setText('模型评审完成；证据引用已校验，语义仍需复核。')
        def local_done(packet):
            if revision!=self.ai_revision:self.ai_busy=False;self.buttons();return
            self.show_ai(packet)
            if remote:
                self.ai_status.setText('本机诊断完成，等待模型评审（最长约一分钟）…');self.task(lambda:ask_model(body),model_done,failed)
            else:self.ai_busy=False;self.buttons();self.ai_status.setText('本机证据诊断完成，未调用大模型。')
        self.task(lambda:build_evidence(body),local_done,failed)

    def export(self,kind):
        if not self.result or self.dirty:self.status.setText('请先完成当前归因。');return
        if kind=='ai' and not self.ai_packet:self.ai_status.setText('请先生成本次AI分析。');return
        extension='html' if kind=='html' else 'json' if kind=='ai' else 'csv'
        path,_=QFileDialog.getSaveFileName(self,'保存报告或数据',f'CH3_{kind}_{self.result["start"]}_{self.result["end"]}.{extension}',f'{extension.upper()} (*.{extension})')
        if path:self.write_export(kind,path)

    def write_export(self,kind,path):
        if kind=='html':text=report_html(self.result,self.labels,self.dataset().get('note',''),self.analysis_input,self.ai_packet)
        elif kind=='ai':text=json.dumps(self.ai_packet,ensure_ascii=False,indent=2)
        else:text=csv_text(self.result['stats']['terms'] if kind=='coefficients' else self.result[kind])
        Path(path).write_text(text,encoding='utf-8');self.status.setText('已保存：'+Path(path).name)

    def closeEvent(self,event):
        self.analysis_revision+=1;self.ai_revision+=1;self.timer.stop();super().closeEvent(event)
