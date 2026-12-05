"""Native QPainter charts: no HTML renderer, JavaScript, or browser engine."""
import math
from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget, QSizePolicy

COLORS={'MKT':'#5571dd','SMB':'#209582','VMG':'#aa70bd','alpha':'#ba8a35','remaining':'#94a3b8','actual':'#243650'}
NAMES={'MKT':'市场','SMB':'规模','VMG':'价值','alpha':'Alpha','remaining':'因子后剩余','actual':'实际收益'}


class NativeChart(QWidget):
    def __init__(self,kind,parent=None):
        super().__init__(parent);self.kind=kind;self.result=None
        self.setMinimumHeight(245 if kind in ('beta','mean') else 285)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)

    def set_result(self,result):
        self.result=result;self.update()

    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor('#ffffff'));p.setFont(QFont('Microsoft YaHei UI',10))
        if not self.result:
            p.setPen(QColor('#7c8ca2'));p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'运行归因后显示图表');return
        if self.kind=='beta':self.draw_beta(p)
        elif self.kind=='mean':self.draw_mean(p)
        else:self.draw_time(p)

    def text(self,p,x,y,w,h,text,color='#53677f',align=Qt.AlignmentFlag.AlignLeft|Qt.AlignmentFlag.AlignVCenter):
        p.setPen(QColor(color));p.drawText(QRectF(x,y,w,h),align,str(text))

    def draw_beta(self,p):
        terms=self.result['stats']['terms'][1:];left=100;right=self.width()-155
        lo=min(-.2,*[t['low'] for t in terms]);hi=max(.4,*[t['high'] for t in terms]);pad=(hi-lo)*.1;lo-=pad;hi+=pad
        xp=lambda x:left+(x-lo)/(hi-lo)*(right-left)
        p.setPen(QPen(QColor('#c4cedc'),1,Qt.PenStyle.DashLine));p.drawLine(QPointF(xp(0),12),QPointF(xp(0),205))
        for i,t in enumerate(terms):
            y=45+i*65;f=t['name'];color=QColor(COLORS[f]);self.text(p,10,y-16,85,30,NAMES[f]+' '+f)
            p.setPen(QPen(color,3));p.drawLine(QPointF(xp(t['low']),y),QPointF(xp(t['high']),y))
            p.drawLine(QPointF(xp(t['low']),y-6),QPointF(xp(t['low']),y+6));p.drawLine(QPointF(xp(t['high']),y-6),QPointF(xp(t['high']),y+6))
            p.setBrush(color);p.drawEllipse(QPointF(xp(t['estimate']),y),5,5)
            self.text(p,right+12,y-18,140,22,f"β {t['estimate']:+.3f}")
            self.text(p,right+12,y+4,140,20,f"[{t['low']:+.2f}, {t['high']:+.2f}]",'#8a98ad')
        self.text(p,left,213,100,25,f'{lo:.2f}');self.text(p,right-65,213,70,25,f'{hi:.2f}')

    def draw_mean(self,p):
        rows=[(f,self.result['mean'][f]*100) for f in ('MKT','SMB','VMG','alpha')]
        limit=max(.001,*[abs(v) for f,v in rows])*1.15;left=95;right=self.width()-95;mid=(left+right)/2
        p.setPen(QPen(QColor('#ccd5e2'),1));p.drawLine(QPointF(mid,20),QPointF(mid,205))
        for i,(f,v) in enumerate(rows):
            y=28+i*43;end=mid+v/limit*(right-left)/2
            self.text(p,8,y,82,28,NAMES[f]);p.fillRect(QRectF(min(mid,end),y+7,max(abs(end-mid),1),14),QColor(COLORS[f]))
            self.text(p,right+8,y,84,28,f'{v:+.3f}')
        self.text(p,8,209,self.width()-16,30,f"实际月均分析收益 {self.result['mean']['actual']*100:+.3f}%  ·  单位：百分点/月")

    def draw_time(self,p):
        rolling=self.kind=='rolling';rows=self.result['rolling'] if rolling else self.result['monthly']
        if not rows:
            self.text(p,20,70,self.width()-40,100,f"当前没有完整的{self.result['window']}个月滚动窗口",align=Qt.AlignmentFlag.AlignCenter);return
        fields=('MKT','SMB','VMG') if rolling else ('MKT','SMB','VMG','remaining','actual')
        left=64;right=self.width()-24;top=47;bottom=self.height()-40
        vals=[r[f]*(1 if rolling else 100) for r in rows for f in fields]
        lo=min(0,min(vals));hi=max(0,max(vals));pad=max((hi-lo)*.1,.001);lo-=pad;hi+=pad
        xp=lambda i:(left+right)/2 if len(rows)==1 else left+i/(len(rows)-1)*(right-left)
        yp=lambda y:bottom-(y-lo)/(hi-lo)*(bottom-top)
        for j in range(5):
            value=lo+(hi-lo)*j/4;y=yp(value)
            p.setPen(QPen(QColor('#edf1f6'),1));p.drawLine(QPointF(left,y),QPointF(right,y))
            self.text(p,2,y-10,55,20,f'{value:.2f}'+('' if rolling else '%'))
        p.setPen(QPen(QColor('#b9c5d5'),1,Qt.PenStyle.DashLine));p.drawLine(QPointF(left,yp(0)),QPointF(right,yp(0)))
        for k,f in enumerate(fields):
            color=QColor(COLORS[f]);p.setPen(QPen(color,2 if f=='actual' else 1.5));p.setBrush(color)
            points=[QPointF(xp(i),yp(r[f]*(1 if rolling else 100))) for i,r in enumerate(rows)]
            for a,b in zip(points,points[1:]):p.drawLine(a,b)
            if len(points)==1:p.drawEllipse(points[0],4,4)
            self.text(p,65+k*110,8,108,25,NAMES[f],COLORS[f])
        self.text(p,left,bottom+7,110,24,rows[0].get('date',''))
        self.text(p,right-100,bottom+7,105,24,rows[-1].get('date',''),align=Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)

    def mouseMoveEvent(self,event):
        if self.kind not in ('monthly','rolling') or not self.result:return
        rows=self.result['rolling'] if self.kind=='rolling' else self.result['monthly']
        if not rows:return
        width=max(1,self.width()-88);index=round((event.position().x()-64)/width*(len(rows)-1));row=rows[max(0,min(index,len(rows)-1))]
        fields=('MKT','SMB','VMG') if self.kind=='rolling' else ('actual','MKT','SMB','VMG','remaining')
        self.setToolTip(row['date']+'\n'+'\n'.join(f"{NAMES[f]}：{row[f]:+.4f}" if self.kind=='rolling' else f"{NAMES[f]}：{row[f]*100:+.6f}%" for f in fields))
