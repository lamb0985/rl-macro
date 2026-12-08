"""Scalable blueprint input diagrams, drawn with Qt rather than raster assets."""
from PySide6.QtCore import Qt,QRectF,QRect,Signal
from PySide6.QtGui import QPainter,QColor,QPen,QFont,QPainterPath,QPixmap
from pathlib import Path
import base64
from PySide6.QtWidgets import QWidget,QToolTip

class Blueprint(QWidget):
    selected=Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumSize(640,390)
        self.family='Generic'
        self.active=set()
        self.live_axes={}
        self.show_actions=False
        self.setMouseTracking(True)
        self.pending=None
        self.mapping={}
        self.hits=[]
        self.art=QPixmap()
        asset=Path(__file__).resolve().parent/'assets'/'approved-blueprint.webp.b64'
        if asset.is_file():
            self.art.loadFromData(base64.b64decode(asset.read_bytes()))
        self.art_rect=None
    def configure(self,family,mapping,pending=None,active=None):
        self.family=family
        self.mapping=mapping
        self.pending=pending
        if active is not None:self.active=set(active)
        self.update()
    def set_live_inputs(self,active,axes):
        active=set(active);axes=dict(axes)
        if active!=self.active or axes!=self.live_axes:
            self.active=active;self.live_axes=axes;self.update()
    def is_active(self,c):
        return c in self.active or c+'+' in self.active or c+'-' in self.active
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(),QColor('#0b1729'))
        self.art_rect=None
        if self.family in ('DualSense','DualShock 4','Xbox','8BitDo','Generic','Keyboard / Mouse'):
            self.paint_art(p)
            return
        scale=min(self.width()/640,self.height()/360)
        p.translate((self.width()-640*scale)/2,(self.height()-360*scale)/2)
        p.scale(scale,scale)
        self.hits=[]
        p.setPen(QPen(QColor('#14283e'),.6))
        for x in range(0,641,20):p.drawLine(x,0,x,360)
        for y in range(0,361,20):p.drawLine(0,y,640,y)
        line=QColor('#a3d3ff')
        p.setPen(QPen(QColor('#42688f'),1.2)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(5,5,630,350),12,12)
        p.setFont(QFont('Sans Serif',11))
        def outline():
            p.setPen(QPen(line,1.6));p.setBrush(QColor('#102238'))
        def target(c,label,x,y,w=42,h=34,roundness=8):
            rect=QRectF(x-w/2,y-h/2,w,h)
            hot=c==self.pending or self.is_active(c)
            p.setPen(QPen(QColor('#50fa7b') if hot else line,2 if hot else 1.2))
            p.setBrush(QColor('#235363') if hot else QColor('#102238'))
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
        # Inner grip seams and shell contours, following the silhouette.
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor('#42688f'),1.2))
        seam=QPainterPath()
        seam.moveTo(165,81);seam.cubicTo(220,94,222,135,194,190)
        seam.cubicTo(155,254,120,292,97,299)
        p.drawPath(seam)
        seam=QPainterPath()
        seam.moveTo(475,81);seam.cubicTo(420,94,418,135,446,190)
        seam.cubicTo(485,254,520,292,543,299)
        p.drawPath(seam)
        if self.family=='DualShock 4':
            p.drawRoundedRect(QRectF(230,72,180,75),8,8)
        p.setPen(QPen(QColor('#42688f'),1.1))
        p.drawLine(320,151,320,165)
        p.drawEllipse(QRectF(309,166,22,22))
        p.setFont(QFont('Sans Serif',8))
        p.drawText(QRectF(0,325,640,23),Qt.AlignmentFlag.AlignCenter,self.family.upper()+'  /  INPUT BLUEPRINT')
        p.setFont(QFont('Sans Serif',11))
        for c,label,x,y in [('L2','L2',145,22),('R2','R2',495,22),('L1','L1',145,55),('R1','R1',495,55)]:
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
            target(c,label,x,y,34,34,17)
        for prefix,x,y in [('L',150 if asym else 246,126 if asym else 188),('R',394,188)]:
            p.setPen(QPen(QColor('#42688f'),1.3));p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(x-37,y-37,74,74))
            target(prefix+'S',prefix+'3',x,y,49,49,24)
            p.setPen(QPen(line,1))
            p.drawLine(x,y+37,x,y+67)
            target(prefix+'X','X axis',x-30,y+81,57,24)
            target(prefix+'Y','Y axis',x+30,y+81,57,24)
    def paint_art(self,p):
        # Coordinates are measured against the approved 1648 x 928 WebP reference.
        # Scale the source coordinates if the bundled file is encoded at another size.
        self.hits=[]
        if self.art.isNull():
            p.setPen(QColor('#ff5555'))
            p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'Approved blueprint asset could not be loaded')
            return
        family={'DualShock 4':'DualSense','Generic':'Xbox'}.get(self.family,self.family)
        crop={'DualSense':(0,0,824,474),'Xbox':(824,0,824,474),
              '8BitDo':(0,474,824,454),'Keyboard / Mouse':(824,474,824,454)}[family]
        cx,cy,cw,ch=crop
        scale=min(self.width()/cw,self.height()/ch)
        dx=(self.width()-cw*scale)/2
        dy=(self.height()-ch*scale)/2
        self.art_rect=(dx,dy,scale,cx,cy)
        p.translate(dx,dy);p.scale(scale,scale);p.translate(-cx,-cy)
        sx=self.art.width()/1648
        sy=self.art.height()/928
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(QRectF(cx,cy,cw,ch),self.art,QRectF(cx*sx,cy*sy,cw*sx,ch*sy))
        def hit(c,x,y,w,h,label=None):
            rect=QRectF(x-w/2,y-h/2,w,h)
            self.hits.append((rect,c))
            hot=c==self.pending or self.is_active(c)
            if label:
                p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor('#0b192b'))
                p.drawRoundedRect(rect,4,4)
                p.setPen(QColor('#d8eaff'));p.setFont(QFont('Sans Serif',12))
                p.drawText(rect,Qt.AlignmentFlag.AlignCenter,label)
            if self.show_actions and self.mapping.get(c) and not hot:
                p.setPen(QPen(QColor('#8be9fd'),1.7));p.setBrush(QColor(139,233,253,35))
                p.drawRoundedRect(rect,5,5)
            if hot:
                p.setPen(QPen(QColor('#50fa7b'),2.5));p.setBrush(QColor(80,250,123,45))
                p.drawRoundedRect(rect,6,6)
        if family=='DualSense':
            data=[('L2',229,92,91,35),('R2',610,92,91,35),('L1',210,135,85,31),('R1',628,135,75,31),
                  ('BACK',314,162,20,32),('START',526,162,20,32),
                  ('UP',270,197,30,37),('DOWN',270,250,30,39),('LEFT',241,224,32,30),('RIGHT',299,224,32,30),
                  ('Y',570,186,37,37),('X',533,224,37,37),('B',608,224,37,37),('A',570,262,37,37),
                  ('LS',340,400,56,34),('RS',498,400,56,34)]
            sticks=[('L',340,300),('R',498,300)]
        elif family=='Xbox':
            data=[('L2',1046,90,77,30),('R2',1432,90,77,30),('L1',1029,135,75,29),('R1',1452,135,72,29),
                  ('BACK',1202,215,25,25),('START',1274,215,25,25),
                  ('UP',1170,273,29,33),('DOWN',1170,320,29,33),('LEFT',1144,296,30,29),('RIGHT',1196,296,30,29),
                  ('Y',1371,177,40,40),('X',1333,215,40,40),('B',1409,215,40,40),('A',1371,254,40,40),
                  ('LS',1158,408,56,34),('RS',1308,408,56,34)]
            sticks=[('L',1106,213),('R',1301,293)]
        elif family=='8BitDo':
            data=[('L2',220,550,76,29),('R2',610,550,76,29),('L1',205,596,75,29),('R1',627,596,75,29),
                  ('BACK',380,665,23,23),('START',452,665,23,23),
                  ('UP',345,720,28,30),('DOWN',345,770,28,30),('LEFT',320,746,30,28),('RIGHT',370,746,30,28),
                  ('Y',557,635,40,40),('X',518,674,40,40),('B',596,674,40,40),('A',557,712,40,40),
                  ('LS',274,846,56,34),('RS',480,846,56,34)]
            sticks=[('L',277,673),('R',479,747)]
        else:
            data=[]
            rows=[(628,[(896,'esc')]+[(959+30*i,'f'+str(i+1)) for i in range(4)]+[(1098+30*i,'f'+str(i+5)) for i in range(4)]+[(1238+29*i,'f'+str(i+9)) for i in range(4)]),
                  (667,[(895+31*i,k) for i,k in enumerate(['`','1','2','3','4','5','6','7','8','9','0','-','='])]+[(1310,'backspace')]),
                  (698,[(905,'tab')]+[(945+31*i,k) for i,k in enumerate('qwertyuiop')]+[(1254,'['),(1285,']'),(1320,'\\')]),
                  (729,[(910,'capslock')]+[(957+31*i,k) for i,k in enumerate('asdfghjkl')]+[(1236,';'),(1267,"'"),(1310,'enter')]),
                  (759,[(918,'shift')]+[(972+31*i,k) for i,k in enumerate('zxcvbnm')]+[(1189,','),(1220,'.'),(1251,'/'),(1300,'shift')]),
                  (791,[(899,'ctrl'),(934,'win'),(974,'alt'),(1096,'space'),(1220,'alt'),(1258,'win'),(1293,'menu'),(1326,'ctrl')])]
            for y,keys in rows:
                for x,k in keys:hit('key:'+('escape' if k=='esc' else k),x,y,27 if k!='space' else 180,26)
            for k,x,y in [('up',1404,759),('left',1373,790),('down',1405,790),('right',1436,790)]:hit('key:'+k,x,y,29,28)
            hit('mouse:left',1523,662,40,76);hit('mouse:right',1570,662,40,76);hit('mouse:middle',1547,657,16,35)
            return
        if self.family in ('DualShock 4','Generic'):
            title=QRectF(cx+cw*.30,cy+14,cw*.40,42)
            p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor('#0b192b'));p.drawRoundedRect(title,5,5)
            p.setPen(QColor('#d8eaff'));p.setFont(QFont('Sans Serif',18))
            p.drawText(title,Qt.AlignmentFlag.AlignCenter,self.family+' (schematic)')
        for c,x,y,w,h in data:hit(c,x,y,w,h,c if family!='DualSense' and c in ('L1','R1','L2','R2') else None)
        for side,x,y in sticks:
            # Stick click and axis targets are separate.
            hit(side+'S',x,y,39,39)
            hit(side+'X',x-31,y,20,38)
            hit(side+'Y',x,y-31,38,20)
            ax=self.live_axes.get(side+'X',0);ay=self.live_axes.get(side+'Y',0)
            if abs(ax)>0.08 or abs(ay)>0.08:
                p.setPen(QPen(QColor('#50fa7b'),3));p.setBrush(QColor('#50fa7b'))
                p.drawLine(QRectF(x,y,0,0).center(),QRectF(x+ax*28,y-ay*28,0,0).center())
                p.drawEllipse(QRectF(x+ax*28-5,y-ay*28-5,10,10))
    def mouseMoveEvent(self,event):
        if self.art_rect and self.show_actions:
            dx,dy,scale,cx,cy=self.art_rect
            x=(event.position().x()-dx)/scale+cx
            y=(event.position().y()-dy)/scale+cy
            for rect,c in reversed(self.hits):
                if rect.contains(x,y):
                    QToolTip.showText(event.globalPosition().toPoint(),str(self.mapping.get(c) or 'Unassigned'),self)
                    return
            QToolTip.hideText()
        super().mouseMoveEvent(event)
    def mousePressEvent(self,event):
        if self.art_rect:
            dx,dy,scale,cx,cy=self.art_rect
            x=(event.position().x()-dx)/scale+cx
            y=(event.position().y()-dy)/scale+cy
            for rect,c in reversed(self.hits):
                if rect.contains(x,y):
                    self.selected.emit(c);return
            super().mousePressEvent(event);return

        scale=min(self.width()/640,self.height()/360)
        x=(event.position().x()-(self.width()-640*scale)/2)/scale
        y=(event.position().y()-(self.height()-360*scale)/2)/scale
        for rect,c in reversed(self.hits):
            if rect.contains(x,y):
                self.selected.emit(c);return
        super().mousePressEvent(event)
