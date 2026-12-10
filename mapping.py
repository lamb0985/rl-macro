"""Device-specific binding editor. Captures raw SDL and focused Qt inputs."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
 QComboBox,QGridLayout,QWidget,QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView)
import pygame
from blueprint import Blueprint
from dropdown import LimitedComboBox

FAMILIES = ('Auto','DualSense','DualShock 4','Xbox','8BitDo','Generic','Keyboard / Mouse')
LABELS = {
 'DualSense':('Cross','Circle','Square','Triangle','L1','R1','Select','Start','L3','R3'),
 'DualShock 4':('Cross','Circle','Square','Triangle','L1','R1','Select','Start','L3','R3'),
 'Xbox':('A','B','X','Y','LB','RB','View','Menu','LS','RS'),
 '8BitDo':('A','B','X','Y','L1','R1','Select','Start','L3','R3'),
 'Generic':('A','B','X','Y','L1','R1','Select','Start','L3','R3')}
CONTROLS=('A','B','X','Y','L1','R1','BACK','START','LS','RS','UP','DOWN','LEFT','RIGHT','LX','LY','RX','RY','L2','R2')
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
        self.resize(1120,650)
        self.setMinimumSize(850,500)
        self.j=joystick
        self.mapping=dict(mapping)
        self.pending=None
        self.selection=None
        self.last=set()
        root=QVBoxLayout(self)
        self.kind=LimitedComboBox(); self.kind.addItems(FAMILIES)
        self.kind.setCurrentText(mapping.get('family','Auto'))
        header=QHBoxLayout()
        header.addWidget(QLabel('DEVICE LAYOUT'))
        header.addWidget(self.kind,1)
        header.addWidget(QLabel(joystick.get_name() if joystick else 'No controller connected'))
        root.addLayout(header)
        self.info=QLabel('Select a control, then press the physical button, move an axis, or press a key.')
        root.addWidget(self.info)
        body=QHBoxLayout(); root.addLayout(body,1)
        self.blueprint=Blueprint(self); body.addWidget(self.blueprint,3)
        self.blueprint.selected.connect(self.arm)
        panel=QVBoxLayout();body.addLayout(panel,1)
        panel.addWidget(QLabel('INPUT ASSIGNMENTS'))
        self.table=QTableWidget(0,2)
        self.table.setHorizontalHeaderLabels(['Control','Physical input'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellClicked.connect(self.choose_row)
        self.table.setMinimumWidth(210)
        panel.addWidget(self.table,1)
        self.rows=[]
        self.kind.currentTextChanged.connect(self.rebuild)
        bar=QHBoxLayout()
        for label,fn in [('Clear selected',self.clear),('Cancel',self.reject),('Save mapping',self.accept)]:
            b=QPushButton(label);b.clicked.connect(fn);bar.addWidget(b)
        root.addLayout(bar)
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(20)
        self.rebuild()
    def rebuild(self):
        f=self.kind.currentText()
        if f=='Auto':f=family(self.j.get_name()) if self.j else 'Generic'
        self.display_family=f
        self.pending=None
        self.selection=None
        names=dict(zip(CONTROLS,LABELS.get(f,LABELS['Generic'])))
        if f in ('DualSense','DualShock 4'):names.update(L2='L2',R2='R2')
        if f=='Keyboard / Mouse':
            self.rows=[(k,k) for k in sorted(self.mapping) if k.startswith(('key:','mouse:'))]
        else:
            self.rows=[(k,names.get(k,k)) for k in CONTROLS]
        self.refresh()
    def choose_row(self,row,column):
        if 0<=row<len(self.rows):self.arm(self.rows[row][0])
    def refresh(self):
        self.blueprint.configure(self.display_family,self.mapping,self.pending,self.last)
        if self.display_family=='Keyboard / Mouse':
            keys={k for k in self.mapping if k.startswith(('key:','mouse:'))}
            if self.selection:keys.add(self.selection)
            self.rows=[(k,k) for k in sorted(keys)]
        self.table.setRowCount(len(self.rows))
        for i,(c,label) in enumerate(self.rows):
            self.table.setItem(i,0,QTableWidgetItem(label))
            self.table.setItem(i,1,QTableWidgetItem(self.mapping.get(c,'Unassigned')))
            if c==self.selection:self.table.selectRow(i)
    def arm(self,c):
        self.selection=c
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
        if self.selection:
            self.mapping.pop(self.selection,None)
            self.pending=None
            self.refresh()
            self.info.setText('Binding cleared')
    def poll(self):
        pygame.event.pump()
        try:current=read_inputs(self.j)
        except pygame.error:current=set()
        if self.pending and self.display_family!='Keyboard / Mouse':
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
