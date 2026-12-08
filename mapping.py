"""Device-specific binding editor. Captures raw SDL and focused Qt inputs."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
 QComboBox,QGridLayout,QWidget,QLineEdit)
import pygame
from blueprint import Blueprint

FAMILIES = ('Auto','DualSense','DualShock 4','Xbox','8BitDo','Generic','Keyboard / Mouse')
LABELS = {
 'DualSense':('Cross','Circle','Square','Triangle','L1','R1','Create','Options','L3','R3'),
 'DualShock 4':('Cross','Circle','Square','Triangle','L1','R1','Share','Options','L3','R3'),
 'Xbox':('A','B','X','Y','LB','RB','View','Menu','LS','RS'),
 '8BitDo':('South','East','West','North','L','R','Select','Start','L3','R3'),
 'Generic':('South','East','West','North','L','R','Select','Start','L3','R3')}
CONTROLS=('A','B','X','Y','LB','RB','BACK','START','LS','RS','UP','DOWN','LEFT','RIGHT','LX','LY','RX','RY','LT','RT')
def family(name):
    n=name.lower()
    if '8bitdo' in n:return '8BitDo'
    if 'dualsense' in n or 'ps5' in n:return 'DualSense'
    if 'dualshock' in n or 'ps4' in n or 'wireless controller' in n:return 'DualShock 4'
    if 'xbox' in n or 'x-box' in n:return 'Xbox'
    return 'Generic'

def read_inputs(j):
    if j is None:return set()
    result={f'button:{i}' for i in range(j.get_numbuttons()) if j.get_button(i)}
    for i in range(j.get_numaxes()):
        v=j.get_axis(i)
        if v>.65:result.add(f'axis:{i}:+')
        if v<-.65:result.add(f'axis:{i}:-')
    for i in range(j.get_numhats()):
        x,y=j.get_hat(i)
        for active,label in ((x>0,'right'),(x<0,'left'),(y>0,'up'),(y<0,'down')):
            if active:result.add(f'hat:{i}:{label}')
    return result

class MappingDialog(QDialog):
    def __init__(self,parent,joystick,mapping):
        super().__init__(parent)
        self.setWindowTitle('Input mapping')
        self.resize(720,470)
        self.j=joystick
        self.mapping=dict(mapping)
        self.pending=None
        self.last=set()
        root=QVBoxLayout(self)
        self.kind=QComboBox(); self.kind.addItems(FAMILIES)
        self.kind.setCurrentText(mapping.get('family','Auto'))
        root.addWidget(self.kind)
        self.info=QLabel('Select a control, then press the physical button, move an axis, or press a key.')
        root.addWidget(self.info)
        self.blueprint=Blueprint(self); root.addWidget(self.blueprint)
        self.blueprint.selected.connect(self.arm)
        self.grid=QGridLayout(); root.addLayout(self.grid)
        self.buttons={}
        self.kind.currentTextChanged.connect(self.rebuild)
        bar=QHBoxLayout()
        for label,fn in [('Clear selected',self.clear),('Cancel',self.reject),('Save mapping',self.accept)]:
            b=QPushButton(label);b.clicked.connect(fn);bar.addWidget(b)
        root.addLayout(bar)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(20)
        self.rebuild()
    def rebuild(self):
        while self.grid.count():
            item=self.grid.takeAt(0)
            if item.widget():item.widget().deleteLater()
        self.buttons={}
        f=self.kind.currentText()
        if f=='Auto':f=family(self.j.get_name()) if self.j else 'Generic'
        self.display_family=f
        names=dict(zip(CONTROLS,LABELS.get(f,LABELS['Generic'])))
        positions={'LT':(0,0),'RT':(0,4),'LB':(1,0),'RB':(1,4),'UP':(2,1),'LEFT':(3,0),'DOWN':(4,1),'RIGHT':(3,2),'Y':(2,5),'X':(3,4),'B':(3,6),'A':(4,5),'BACK':(2,2),'START':(2,4),'LS':(5,1),'RS':(5,5),'LX':(6,0),'LY':(6,1),'RX':(6,4),'RY':(6,5)}
        for c in CONTROLS:
            b=QPushButton();b.clicked.connect(lambda checked=False,c=c:self.arm(c))
            self.buttons[c]=(b,names.get(c,c))
            row,col=positions[c];self.grid.addWidget(b,row,col)
        self.refresh()
    def refresh(self):
        self.blueprint.configure(self.display_family,self.mapping,self.pending,self.last)
        for c,(b,label) in self.buttons.items():
            b.setText(label+'\n'+self.mapping.get(c,'Unassigned'))
            b.setStyleSheet('border:2px solid #50fa7b' if c==self.pending else '')
    def arm(self,c):
        self.pending=c
        try:self.last=read_inputs(self.j)
        except pygame.error:self.last=set()
        self.info.setText('Waiting for input: '+c)
        self.refresh()
    def bind(self,token):
        if self.pending:
            self.mapping[self.pending]=token
            self.pending=None;self.refresh();self.info.setText('Binding captured')
    def clear(self):
        if self.pending:self.mapping.pop(self.pending,None);self.pending=None;self.refresh()
    def poll(self):
        pygame.event.pump()
        try:current=read_inputs(self.j)
        except pygame.error:current=set()
        if self.pending and self.kind.currentText()!='Keyboard / Mouse':
            new=current-self.last
            if new:self.bind(sorted(new)[0])
        self.last=current
        self.blueprint.configure(self.display_family,self.mapping,self.pending,current)
    def keyPressEvent(self,event):
        if self.pending and event.key()!=Qt.Key.Key_Escape:
            self.bind('key:'+str(event.key()));event.accept()
        else:super().keyPressEvent(event)
    def mousePressEvent(self,event):
        if self.pending:
            self.bind('mouse:'+str(event.button().value));event.accept()
        else:super().mousePressEvent(event)
    def accept(self):
        self.mapping['family']=self.kind.currentText()
        super().accept()
