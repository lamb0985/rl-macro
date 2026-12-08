"""Scalable blueprint input diagrams, drawn with Qt rather than raster assets."""
from PySide6.QtCore import Qt,QRectF,Signal
from PySide6.QtGui import QPainter,QColor,QPen,QFont,QPainterPath
from PySide6.QtWidgets import QWidget

class Blueprint(QWidget):
    selected=Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(480,260)
        self.family='Generic'
        self.active=set()
        self.pending=None
        self.mapping={}
        self.hits=[]
    def configure(self,family,mapping,pending=None,active=None):
        self.family=family
        self.mapping=mapping
        self.pending=pending
        self.active=active or set()
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor('#0b1729'))
        scale=min(self.width()/640,self.height()/320)
        p.translate((self.width()-640*scale)/2,(self.height()-320*scale)/2)
        p.scale(scale,scale)
        self.hits=[]
        p.setPen(QPen(QColor('#14283e'),.6))
        for x in range(0,641,20):p.drawLine(x,0,x,320)
        for y in range(0,321,20):p.drawLine(0,y,640,y)
        line=QColor('#8dbde8')
        p.setFont(QFont('Sans Serif',11))
        def outline():
            p.setPen(QPen(line,1.6));p.setBrush(QColor('#102238'))
        def target(c,label,x,y,w=42,h=34,roundness=8):
            rect=QRectF(x-w/2,y-h/2,w,h)
            hot=c==self.pending or self.mapping.get(c) in self.active
            p.setPen(QPen(QColor('#50fa7b') if hot else line,2 if hot else 1.2))
            p.setBrush(QColor('#235363') if hot else QColor('#142b43'))
            p.drawRoundedRect(rect,roundness,roundness)
            p.setPen(QColor('#e0efff'))
            p.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
            self.hits.append((rect,c))
        if self.family=='Keyboard / Mouse':
            # Compact ANSI-style layout, all displayed keys are selectable.
            outline();p.drawRoundedRect(QRectF(12,70,486,193),10,10)
            rows=[['Esc','F1','F2','F3','F4','F5','F6','F7','F8','F9','F10','F11','F12'],
                  list('1234567890')+['-','=','Back'],
                  ['Tab']+list('QWERTYUIOP')+['[',']'],
                  ['Caps']+list('ASDFGHJKL')+[';',"'","Enter"],
                  ['Shift']+list('ZXCVBNM')+[',','.','/','Shift'],
                  ['Ctrl','Win','Alt','Space','Alt','Ctrl']]
            for row,keys in enumerate(rows):
                x=30
                for key in keys:
                    w=100 if key=='Space' else 34
                    target('key:'+key.lower(),key,x+w/2,88+row*30,w-3,26,3)
                    x+=w
            outline();p.drawRoundedRect(QRectF(520,84,100,164),45,45)
            target('mouse:left','LMB',547,115,38,48)
            target('mouse:right','RMB',593,115,38,48)
            target('mouse:middle','MMB',570,160,40,25)
            return
        ps=self.family in ('DualSense','DualShock 4')
        asym=self.family in ('Xbox','8BitDo')
        outline()
        path=QPainterPath()
        path.moveTo(165,76);path.cubicTo(115,62,88,110,70,195)
        path.cubicTo(39,330,111,323,162,247)
        path.cubicTo(186,215,201,216,244,216)
        path.lineTo(396,216);path.cubicTo(439,216,454,215,478,247)
        path.cubicTo(529,323,601,330,570,195)
        path.cubicTo(552,110,525,62,475,76)
        path.quadTo(320,58,165,76);path.closeSubpath()
        p.drawPath(path)
        for c,label,x,y in [('LT','L2' if ps else 'LT',145,22),('RT','R2' if ps else 'RT',495,22),('LB','L1' if ps else 'LB',145,55),('RB','R1' if ps else 'RB',495,55)]:
            target(c,label,x,y,91,28)
        if ps:
            outline();p.drawRoundedRect(QRectF(244,79,152,66),12,12)
        target('BACK','Create' if self.family=='DualSense' else 'Share' if ps else 'View',214,102,64,25)
        target('START','Options' if ps else 'Menu',426,102,64,25)
        dx,dy=(235,178) if asym else (158,142)
        for c,label,x,y in [('UP','↑',dx,dy-30),('DOWN','↓',dx,dy+30),('LEFT','←',dx-30,dy),('RIGHT','→',dx+30,dy)]:
            target(c,label,x,y,29,29,5)
        labels=('×','○','□','△') if ps else ('A','B','X','Y') if asym else ('1','2','3','4')
        for c,label,x,y in zip(('A','B','X','Y'),labels,(482,512,452,482),(178,148,148,118)):
            target(c,label,x,y,30,30,15)
        for prefix,x,y in [('L',150 if asym else 246,126 if asym else 188),('R',394,188)]:
            target(prefix+'S',prefix+'3',x,y,56,56,28)
            target(prefix+'X','X',x-23,y+47,40,24)
            target(prefix+'Y','Y',x+23,y+47,40,24)
    def mousePressEvent(self,event):
        scale=min(self.width()/640,self.height()/320)
        x=(event.position().x()-(self.width()-640*scale)/2)/scale
        y=(event.position().y()-(self.height()-320*scale)/2)/scale
        for rect,c in reversed(self.hits):
            if rect.contains(x,y):
                self.selected.emit(c);return
        super().mousePressEvent(event)
