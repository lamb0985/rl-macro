import sys
import os
os.environ.setdefault('SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS','1')
import json
import threading
import math
from pathlib import Path
if sys.platform.startswith('linux'):
    _root=Path(os.environ.get('RL_MACRO_HOME') or (Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent))
    for _key,_sub in {'TMPDIR':'tmp','XDG_CACHE_HOME':'cache','XDG_CONFIG_HOME':'config','XDG_DATA_HOME':'data','XDG_STATE_HOME':'state','__GL_SHADER_DISK_CACHE_PATH':'cache/nvidia'}.items():
        _path=_root/_sub;_path.mkdir(parents=True,exist_ok=True);os.environ[_key]=str(_path)
from dataclasses import dataclass
from time import monotonic
import pygame
from mapping import family, LABELS
from dropdown import LimitedComboBox
from blueprint import Blueprint
from action_bindings import ActionBindings, ACTIONS, KEYBOARD
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QEvent, QSize
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QTableWidget, QTableWidgetItem,
    QSpinBox, QDoubleSpinBox, QSlider, QCheckBox, QLineEdit, QFileDialog, QMessageBox, QHeaderView,
    QDialog, QMenu, QDialogButtonBox, QFormLayout, QAbstractSpinBox, QAbstractItemView)

BUTTONS = ('A','B','X','Y','L1','R1','BACK','START','LS','RS','UP','DOWN','LEFT','RIGHT')
AXES = ('LX','LY','RX','RY','L2','R2')
STICK_AXES = ('LX','LY','RX','RY')
DIRECTIONS = tuple(axis+sign for axis in STICK_AXES for sign in ('-','+'))
DEFAULT_TURBO_DELAY = 8.333
ACTION_SIGNS = {'Steer Left':'-','Steer Right':'+','Yaw Left':'-','Yaw Right':'+','Pitch Up':'+','Pitch Down':'-'}
def base_axis(control):
    return control[:-1] if control in DIRECTIONS else control
def signed_binding(action,control):
    return control+ACTION_SIGNS[action] if control in STICK_AXES and action in ACTION_SIGNS else control
LEGACY_CONTROLS = {'LB':'L1','RB':'R1','LT':'L2','RT':'R2'}
def canonical(control):
    return LEGACY_CONTROLS.get(control,control)

@dataclass(frozen=True)
class Step:
    control: str
    value: int
    delay: float
    action: str = ''
    direction: str = ''
    explicit_delay: bool = False

def validate(rows):
    result = []
    for row in rows:
        c = canonical(row['control'])
        d = float(row['delay']) if c=='Delay' else float(row.get('delay',0))
        action=row.get('action','')
        if c=='Delay':
            if not math.isfinite(d) or not 0<=d<=60000:raise ValueError('Invalid delay')
            result.append(Step('Delay',0,d,'wait',explicit_delay=True));continue
        if action not in ('','press','release'):raise ValueError('Invalid input action')
        base=ACTIONS.get(c,c)
        if action and c in STICK_AXES:raise ValueError('Select a signed stick direction')
        v=(0 if action=='release' else 1 if base in BUTTONS else 255 if base in ('L2','R2') else 32767) if action else int(row['value'])
        if c not in BUTTONS + AXES + DIRECTIONS + tuple(ACTIONS) or not math.isfinite(d) or not 0 <= d <= 60000:
            raise ValueError('Invalid control or delay')
        base=ACTIONS.get(c,c)
        lo, hi = (0,1) if base in BUTTONS else (0,255) if base in ('L2','R2') else (0,32767) if base in DIRECTIONS else (-32767,32767)
        if not lo <= v <= hi:
            raise ValueError(f'{c} value must be {lo} to {hi}')
        result.append(Step(c,v,d,action,explicit_delay=True))
    return result

def resolve_step(step,target,source):
    """Resolve signed directions to physical axes; retain legacy raw axis values."""
    if target not in BUTTONS+AXES+DIRECTIONS:
        raise ValueError('Assign '+step.control+' in Rocket League Bindings')
    sb,tb=base_axis(source),base_axis(target)
    sm=1 if sb in BUTTONS else 255 if sb in ('L2','R2') else 32767
    tm=1 if tb in BUTTONS else 255 if tb in ('L2','R2') else 32767
    v=step.value
    magnitude=abs(v)/sm
    if tb in BUTTONS:out=int(v!=0)
    elif target in DIRECTIONS:out=round(magnitude*tm)*(-1 if target.endswith('-') else 1)
    elif tb in ('L2','R2'):out=round(magnitude*tm)
    else:out=round(v/sm*tm)
    direction=target if target in DIRECTIONS else ''
    return Step(tb,out,step.delay,step.action,direction,step.explicit_delay)

def sequence_warnings(steps):
    active={}
    warnings=[]
    for i,step in enumerate(steps,1):
        if step.control=='Delay':continue
        control=signed_binding(step.control,ACTIONS.get(step.control,step.control))
        axis=base_axis(control)
        if step.value:
            if active.get(axis)==control:
                warnings.append(f'Row {i}: {step.control} already active')
            active[axis]=control
        else:
            if axis not in active or (control in DIRECTIONS and active[axis]!=control):
                warnings.append(f'Row {i}: {step.control} is not active')
            else:active.pop(axis,None)
    if active:warnings.append('End of sequence: still active: '+', '.join(active.values()))
    return warnings

def confirm_sequence(parent,rows):
    warnings=sequence_warnings(validate(rows))
    if not warnings:return True
    return QMessageBox.question(parent,'Sequence warnings','\n'.join(warnings)+'\n\nContinue anyway?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

def zero_delay_value(value):
    value=float(value)
    if not math.isfinite(value) or not 0<=value<=100:
        raise ValueError('Zero-delay interval must be between 0 and 100 ms')
    return value

def effective_delay(delay, explicit_delay, zero_delay_ms):
    return zero_delay_ms if delay==0 else delay

def activation_mode(profile):
    mode=profile.get('activation_mode','toggle' if profile.get('repeat_from') is not None else 'once')
    if mode not in ('once','held','toggle'):raise ValueError('Invalid activation mode')
    return mode

def repeat_bounds(profile):
    """Inclusive zero-based loop bounds; legacy repeat_from remains compatible."""
    mode=activation_mode(profile)
    if mode=='once':return None,None
    n=len(profile['steps'])
    if not n:return None,None
    start=profile.get('repeat_from') if mode=='toggle' else None
    end=profile.get('repeat_to') if mode=='toggle' else None
    start=0 if start is None else start
    end=n-1 if end is None else end
    if type(start) is not int or type(end) is not int or not 0<=start<=end<n:
        raise ValueError('Invalid repeat range')
    if profile.get('repeat_to') is not None and mode=='toggle' and end<=start:
        raise ValueError('Repeat To must be after Repeat From')
    return start,end

def editor_profile(profile):
    """Fold legacy standalone waits into input rows; preserve the leading wait and loop target."""
    rows=[];initial=float(profile.get('initial_delay',0));mapping={}
    for i,source in enumerate(profile['steps']):
        row=dict(source)
        if row['control']=='Delay':
            if rows:
                if 'delay' in rows[-1] and (float(rows[-1]['delay'])==0 or float(row['delay'])==0):
                    raise ValueError('Cannot combine multiple waits including an explicit zero without changing timing')
                rows[-1]['delay']=float(rows[-1].get('delay',0))+float(row['delay'])
            else:
                if float(row['delay'])==0:raise ValueError('Cannot fold an explicit leading zero wait without changing timing')
                initial+=float(row['delay'])
        else:
            mapping[i]=len(rows);rows.append(row)
    result=dict(profile,steps=rows,initial_delay=initial)
    if profile.get('repeat_from') is not None:
        if profile['repeat_from'] not in mapping:raise ValueError('Repeat starts on a standalone delay; cannot fold without changing timing')
        result['repeat_from']=mapping[profile['repeat_from']]
    if profile.get('repeat_to') is not None:
        if profile['repeat_to'] not in mapping:raise ValueError('Repeat ends on a standalone delay; cannot fold without changing timing')
        result['repeat_to']=mapping[profile['repeat_to']]
    return result

def frames(steps,individual=False):
    """Consecutive zero-delay changes share a single output report."""
    if individual:
        for step in steps:
            if step.control=='Delay':yield [],step.delay
            else:yield [(step.control,step.value,step.action,step.direction)],step.delay
        return
    pending=[]
    for step in steps:
        if step.control=='Delay':
            if pending:yield pending,step.delay;pending=[]
            else:yield [],step.delay
            continue
        pending.append((step.control,step.value,step.action,step.direction))
        if step.delay:
            yield pending,step.delay
            pending=[]
    if pending:yield pending,0

class Output:
    def __init__(self):
        if sys.platform == 'win32':
            import vgamepad as vg
            self.vg = vg
            self.pad = vg.VX360Gamepad()
            self.buttons = dict(zip(BUTTONS, ('A','B','X','Y','LEFT_SHOULDER','RIGHT_SHOULDER','BACK','START','LEFT_THUMB','RIGHT_THUMB','DPAD_UP','DPAD_DOWN','DPAD_LEFT','DPAD_RIGHT')))
        elif sys.platform.startswith('linux'):
            from evdev import UInput, AbsInfo, ecodes as e
            self.e = e
            self.buttons = dict(zip(BUTTONS, (e.BTN_SOUTH,e.BTN_EAST,e.BTN_NORTH,e.BTN_WEST,e.BTN_TL,e.BTN_TR,e.BTN_SELECT,e.BTN_START,e.BTN_THUMBL,e.BTN_THUMBR,e.BTN_DPAD_UP,e.BTN_DPAD_DOWN,e.BTN_DPAD_LEFT,e.BTN_DPAD_RIGHT)))
            self.axes = dict(zip(AXES,(e.ABS_X,e.ABS_Y,e.ABS_RX,e.ABS_RY,e.ABS_Z,e.ABS_RZ)))
            self.pad = UInput({e.EV_KEY:list(self.buttons.values()), e.EV_ABS:[(code,AbsInfo(0,0 if name in ('L2','R2') else -32767,255 if name in ('L2','R2') else 32767,0,0,0)) for name,code in self.axes.items()]}, name='RL Macro Virtual Gamepad',vendor=0x045e,product=0x028e)
        else:
            raise RuntimeError('Unsupported OS')
        self.values = dict.fromkeys(BUTTONS+AXES,0)

    def set(self,c,v,flush=True):
        self.values[c]=v
        if sys.platform == 'win32':
            if c in BUTTONS:
                b=getattr(self.vg.XUSB_BUTTON,'XUSB_GAMEPAD_'+self.buttons[c])
                (self.pad.press_button if v else self.pad.release_button)(button=b)
            elif c in ('LX','LY'):
                self.pad.left_joystick(x_value=self.values['LX'],y_value=self.values['LY'])
            elif c in ('RX','RY'):
                self.pad.right_joystick(x_value=self.values['RX'],y_value=self.values['RY'])
            elif c=='L2': self.pad.left_trigger(value=v)
            elif c=='R2': self.pad.right_trigger(value=v)
            if flush:self.pad.update()
        else:
            self.pad.write(self.e.EV_KEY if c in BUTTONS else self.e.EV_ABS,
                           (self.buttons if c in BUTTONS else self.axes)[c],-v if c in ('LY','RY') else v)
            if flush:self.pad.syn()

    def flush(self):
        if sys.platform=='win32':self.pad.update()
        else:self.pad.syn()

    def close(self):
        if sys.platform=='win32':
            self.pad.reset()
            self.pad.update()
        else:
            try:
                for c in self.values: self.set(c,0)
            finally: self.pad.close()

class DelayControl(QWidget):
    """Fine adjustment slider, with the full existing delay range available by typing."""
    def __init__(self, value=0, parent=None):
        super().__init__(parent)
        layout=QHBoxLayout(self)
        layout.setContentsMargins(2,0,2,0);layout.setSpacing(6)
        self.slider=QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0,999999)
        self.slider.setSingleStep(1);self.slider.setPageStep(1000)
        self.slider.setMinimumWidth(70)
        self.slider.setToolTip('Fine adjustment: 0.000–999.999 ms; type up to 60000 ms')
        self.field=QDoubleSpinBox()
        self.field.setDecimals(3);self.field.setRange(0,60000)
        self.field.setSingleStep(0.001)
        self.field.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.field.setKeyboardTracking(False)
        self.field.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.field.setFixedWidth(self.field.fontMetrics().horizontalAdvance('00000.000')+18)
        self.field.setToolTip('Milliseconds; manual range 0.000–60000.000')
        layout.addWidget(self.slider,1);layout.addWidget(self.field)
        layout.addWidget(QLabel('ms'))
        self.field.setValue(float(value))
        self.slider.setValue(min(999999,round(self.field.value()*1000)))
        self.slider.valueChanged.connect(self.slider_changed)
        self.field.valueChanged.connect(self.field_changed)
    def slider_changed(self,value):
        self.field.setValue(value/1000)
    def field_changed(self,value):
        previous=self.slider.blockSignals(True)
        try:self.slider.setValue(min(999999,round(value*1000)))
        finally:self.slider.blockSignals(previous)
    def value(self):
        self.field.interpretText()
        return self.field.value()

class SequenceDialog(QDialog):
    def __init__(self,parent,profile):
        super().__init__(parent)
        profile=editor_profile(profile)
        self.setWindowTitle('Macro sequence')
        self.resize(920,480)
        root=QVBoxLayout(self)
        self.name=QLineEdit(profile['name']);root.addWidget(self.name)
        initial=QHBoxLayout();initial.addWidget(QLabel('Initial delay'))
        self.initial_delay=DelayControl(profile.get('initial_delay',0))
        initial.addWidget(self.initial_delay);root.addLayout(initial)
        self.table=QTableWidget(0,3)
        self.table.setHorizontalHeaderLabels(['Control','Action','Delay (ms)'])
        if parent is not None:
            indicator=QLabel(parent.zero_delay_text());indicator.setStyleSheet(parent.zero_delay_style());root.addWidget(indicator)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        self.table.verticalHeader().setDefaultSectionSize(38)
        root.addWidget(self.table)
        # Movable vertical sections preserve the actual widgets and their values.
        self.table.verticalHeader().setSectionsMovable(True)
        self.table.verticalHeader().setSectionsClickable(True)
        self.table.verticalHeader().setToolTip('Click and drag a row number to reorder commands')
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.verticalHeader().sectionMoved.connect(self.rows_changed)
        self._building=True
        for row in profile['steps']:self.add_row(self.table.rowCount(),row)
        self._building=False
        mode_bar=QHBoxLayout();root.addLayout(mode_bar)
        from PySide6.QtWidgets import QButtonGroup
        self.mode_group=QButtonGroup(self);self.mode_group.setExclusive(True)
        self.modes={}
        for key,label in [('once','Fire Once'),('held','Fire While Held'),('toggle','Toggle')]:
            check=QCheckBox(label);self.mode_group.addButton(check);self.modes[key]=check;mode_bar.addWidget(check)
        self.modes[activation_mode(profile)].setChecked(True)
        range_bar=QHBoxLayout();root.addLayout(range_bar)
        self.from_check=QCheckBox('Repeat From');self.from_combo=LimitedComboBox()
        self.to_check=QCheckBox('Repeat To');self.to_combo=LimitedComboBox()
        for w in (self.from_check,self.from_combo,self.to_check,self.to_combo):range_bar.addWidget(w)
        self.from_check.setChecked(profile.get('repeat_from') is not None)
        self.to_check.setChecked(profile.get('repeat_to_enabled',profile.get('repeat_to') is not None))
        self.from_check.toggled.connect(self.refresh_repeat)
        self.to_check.toggled.connect(self.refresh_repeat)
        self.from_combo.currentIndexChanged.connect(self.refresh_repeat)
        self.mode_group.buttonToggled.connect(self.refresh_repeat)
        self.refresh_repeat()
        if profile.get('repeat_from') is not None:
            self.from_combo.setCurrentIndex(max(0,self.from_combo.findData(profile['repeat_from'])))
        if profile.get('repeat_to') is not None:
            self.to_combo.setCurrentIndex(max(0,self.to_combo.findData(profile['repeat_to'])))
        bar=QHBoxLayout()
        for label,fn in [('Add',lambda:self.add_row(self.table.rowCount())),('Insert',self.insert_row),('Delete action',self.delete)]:
            b=QPushButton(label);b.clicked.connect(fn);bar.addWidget(b)
        root.addLayout(bar)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject)
        root.addWidget(buttons)
    def visual_rows(self):
        header=self.table.verticalHeader()
        return [header.logicalIndex(i) for i in range(self.table.rowCount())]
    def rows_changed(self,*_):
        if getattr(self,'_building',True):return
        self.refresh_repeat()
    def insert_row(self):
        current=self.table.currentRow()
        visual=self.table.verticalHeader().visualIndex(current) if current>=0 else 0
        self.add_row(self.table.rowCount())
        header=self.table.verticalHeader()
        header.moveSection(header.count()-1,max(0,visual))
        self.refresh_repeat()
    def refresh_repeat(self,*_):
        if not hasattr(self,'from_combo'):return
        toggle=self.modes['toggle'].isChecked()
        n=self.table.rowCount()
        header=self.table.verticalHeader()
        self.table.setVerticalHeaderLabels([str(header.visualIndex(i)+1) for i in range(n)])
        old_from=self.from_combo.currentData()
        old_to=self.to_combo.currentData()
        self.from_combo.blockSignals(True);self.to_combo.blockSignals(True)
        self.from_combo.clear()
        for i in range(n):self.from_combo.addItem(str(i+1),i)
        if old_from is not None:self.from_combo.setCurrentIndex(max(0,self.from_combo.findData(old_from)))
        start=self.from_combo.currentData() if self.from_check.isChecked() else 0
        start=0 if start is None else start
        self.to_combo.clear();self.to_combo.addItem('END',None)
        for i in range(start+1,n):self.to_combo.addItem(str(i+1),i)
        if old_to is not None:self.to_combo.setCurrentIndex(max(0,self.to_combo.findData(old_to)))
        self.from_combo.blockSignals(False);self.to_combo.blockSignals(False)
        self.from_check.setEnabled(toggle and n>0)
        eligible=n>1 and start<n-1
        if not eligible and self.to_check.isChecked():
            self.to_check.blockSignals(True);self.to_check.setChecked(False);self.to_check.blockSignals(False)
        self.to_check.setEnabled(toggle and eligible)
        self.from_combo.setEnabled(toggle and n>0 and self.from_check.isChecked())
        self.to_combo.setEnabled(self.to_check.isEnabled() and self.to_check.isChecked())
    def add_row(self,i,row=None):
        row=row or dict(control='Jump',action='press')
        self.table.insertRow(i)
        control=LimitedComboBox()
        parent=self.parent()
        kind=parent.kind() if parent is not None else 'Generic'
        for action in ACTIONS:
            label=parent.action_label(action) if parent is not None else action_label(action,kind,ACTIONS,KEYBOARD)
            control.addItem(label,action)
        for label,key in control_options(kind):control.addItem(label,key)
        step=validate([row])[0];key=step.control;initial=step.value
        if key in STICK_AXES:
            key+= '-' if initial<0 else '+'
            initial=abs(initial)
        control.setCurrentIndex(control.findData(key))
        value=LimitedComboBox()
        delay=DelayControl(row.get('delay',0))
        value.addItem('Press','press');value.addItem('Release','release')
        value.setCurrentIndex(1 if initial==0 else 0)
        base=ACTIONS.get(key,key)
        full=1 if base in BUTTONS else 255 if base in ('L2','R2') else 32767
        if not step.action and abs(initial) not in (0,full):value.addItem('Legacy: '+str(initial),initial);value.setCurrentIndex(2)
        self.table.setCellWidget(i,0,control);self.table.setCellWidget(i,1,value);self.table.setCellWidget(i,2,delay)
        self.refresh_repeat()
    def delete(self):
        if self.table.currentRow()>=0:self.table.removeRow(self.table.currentRow());self.refresh_repeat()
    def accept(self):
        try:
            self.result_profile={'name':self.name.text().strip() or 'Untitled','steps':[
                dict(control=self.table.cellWidget(i,0).currentData(),action=self.table.cellWidget(i,1).currentData(),delay=self.table.cellWidget(i,2).value())
                for i in self.visual_rows()]}
            self.result_profile['initial_delay']=self.initial_delay.value()
            for row in self.result_profile['steps']:
                if isinstance(row['action'],int):row['value']=row.pop('action')
            mode=next(k for k,v in self.modes.items() if v.isChecked())
            self.result_profile.update(activation_mode=mode,repeat_from=None,repeat_to=None,repeat_to_enabled=False)
            if mode=='toggle':
                if self.from_check.isChecked():self.result_profile['repeat_from']=self.from_combo.currentData()
                if self.to_check.isEnabled() and self.to_check.isChecked():
                    self.result_profile['repeat_to']=self.to_combo.currentData()
                    self.result_profile['repeat_to_enabled']=True
            repeat_bounds(self.result_profile)
            if not confirm_sequence(self,self.result_profile['steps']):return
        except Exception as e:QMessageBox.warning(self,'Invalid sequence',str(e));return
        super().accept()

class GameBindings(QDialog):
    def __init__(self,parent,kind,controller,keyboard):
        super().__init__(parent);self.setWindowTitle('Rocket League Bindings');self.resize(1130,680)
        self.kind=kind
        root=QVBoxLayout(self);root.addWidget(QLabel('Game action assignments — changes are saved only in RL Macro.'))
        body=QHBoxLayout();root.addLayout(body,1)
        visual=QVBoxLayout();body.addLayout(visual,3)
        self.art=Blueprint(self);self.art.show_actions=True;visual.addWidget(self.art,1)
        self.detail=QLabel('Select an action or hover over a highlighted input.');self.detail.setWordWrap(True);self.detail.setMinimumHeight(55);visual.addWidget(self.detail)
        self.live=QLabel('Input detected: None');self.live.setWordWrap(True);self.live.setMinimumHeight(48);self.live.setStyleSheet('color:#8be9fd; font-weight:bold;');visual.addWidget(self.live)
        self.live_device=parent.device.currentData() if hasattr(parent,'device') else None
        self.live_timer=QTimer(self);self.live_timer.timeout.connect(self.poll_inputs)
        self.table=QTableWidget(len(ACTIONS),2);self.table.setHorizontalHeaderLabels(['Game action','Assigned input'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);body.addWidget(self.table,2)
        self.controller=dict(controller);self.keyboard=dict(keyboard)
        self.source=self.keyboard if kind=='Keyboard / Mouse' else self.controller
        for i,a in enumerate(ACTIONS):
            item=QTableWidgetItem(a);item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable);self.table.setItem(i,0,item)
            combo=LimitedComboBox()
            opts=(parent.dashboard_trigger_options() if parent is not None else trigger_options(kind)) if kind=='Keyboard / Mouse' else control_options(kind)
            combo.addItem('--','')
            for label,key in opts:combo.addItem(label,key)
            v=self.source.get(a,'')
            if kind!='Keyboard / Mouse':v=signed_binding(a,v)
            if combo.findData(v)<0:combo.addItem(v,v)
            combo.setCurrentIndex(combo.findData(v))
            self.table.setCellWidget(i,1,combo);combo.currentIndexChanged.connect(self.refresh)
        self.art.selected.connect(self.pick)
        self.table.currentCellChanged.connect(self.refresh)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);root.addWidget(buttons)
        self.refresh()
        if self.kind!='Keyboard / Mouse':self.live_timer.start(16)
        else:self.live.setText('Live controller detection requires a selected controller.')
    def poll_inputs(self):
        parent=self.parent()
        pad=getattr(parent,'pads',{}).get(self.live_device)
        if pad is None:
            self.art.set_live_inputs(set(),{})
            self.live.setText('Input detected: Controller unavailable');return
        try:
            pygame.event.pump()
            keys=('A','B','X','Y','BACK',None,'START','LS','RS','L1','R1','UP','DOWN','LEFT','RIGHT')
            active={k for i,k in enumerate(keys) if k and pad.get_button(i)}
            axes={k:max(-1.,min(1.,pad.get_axis(i)*(-1 if k.endswith('Y') else 1)/32767.)) for i,k in enumerate(STICK_AXES)}
            for k,v in axes.items():
                if abs(v)>0.08:active.add(k+('+' if v>0 else '-'))
            for i,k in ((4,'L2'),(5,'R2')):
                v=max(0.,min(1.,pad.get_axis(i)/32767.))
                axes[k]=v
                if v>0.08:active.add(k)
            labels={key:label for label,key in control_options(self.kind)}
            detected=[]
            for key in sorted(active):
                axis=base_axis(key)
                suffix=f' {abs(axes[axis])*100:.0f}%' if axis in axes else ''
                detected.append(labels.get(key,key)+suffix)
            self.art.set_live_inputs(active,axes)
            self.live.setText('Input detected: '+(' | '.join(detected) if detected else 'None'))
        except (pygame.error,RuntimeError):
            self.art.set_live_inputs(set(),{});self.live.setText('Input detected: Controller unavailable')
    def refresh(self,*args):
        inverse={}
        for i,a in enumerate(ACTIONS):
            combo=self.table.cellWidget(i,1)
            if combo:
                key=combo.currentData()
                if key:inverse.setdefault(base_axis(key),[]).append(a)
        row=self.table.currentRow()
        selected=self.table.cellWidget(row,1).currentData() if row>=0 and self.table.cellWidget(row,1) else None
        self.art.configure(self.kind,{k:', '.join(v) for k,v in inverse.items()},pending=base_axis(selected) or None)
        self.detail.setText('Assigned actions: '+', '.join(inverse[base_axis(selected)]) if base_axis(selected) in inverse else 'Select an action or hover over a highlighted input.')
    def pick(self,key):
        row=self.table.currentRow()
        matches=[i for i in range(len(ACTIONS)) if base_axis(self.table.cellWidget(i,1).currentData())==key]
        if matches:
            self.table.setCurrentCell(matches[0],0)
            self.detail.setText('Assigned actions: '+', '.join(list(ACTIONS)[i] for i in matches))
        else:
            self.detail.setText('Unassigned input: '+key+' — use the table to change bindings.')
    def accept(self):
        self.source.update({a:self.table.cellWidget(i,1).currentData() for i,a in enumerate(ACTIONS)})
        super().accept()

def control_options(kind):
    labels=dict(zip(BUTTONS[:10],LABELS.get(kind,LABELS['Generic'])))
    labels.update(UP='D-pad Up',DOWN='D-pad Down',LEFT='D-pad Left',RIGHT='D-pad Right',LX='Left Stick X',LY='Left Stick Y',RX='Right Stick X',RY='Right Stick Y')
    if kind=='Xbox':labels.update(L2='LT',R2='RT')
    result=[(labels.get(c,c),c) for c in BUTTONS+('L2','R2')]
    for axis in STICK_AXES:
        negative,positive=('Left','Right') if axis.endswith('X') else ('Down','Up')
        result.extend([(labels[axis]+'− ('+negative+')',axis+'-'),(labels[axis]+'+ ('+positive+')',axis+'+')])
    return result
def action_label(action,kind,controller,keyboard):
    """Display the current playback binding without changing the logical action ID."""
    if action not in ACTIONS:
        return action
    if kind=='Keyboard / Mouse':
        target=keyboard.get(action,'')
        if target.startswith('key:'):
            key=target[4:]
            label={'ctrl':'Ctrl','alt':'Alt','shift':'Shift','escape':'Escape','esc':'Escape','return':'Enter','up':'Up Arrow','down':'Down Arrow','left':'Left Arrow','right':'Right Arrow'}.get(key.lower(),key.upper() if len(key)==1 or (key.lower().startswith('f') and key[1:].isdigit()) else key.title())
        elif target.startswith('mouse:'):
            label=target[6:].title()+' Mouse'
        else:
            label='Unbound'
    else:
        target=signed_binding(action,controller.get(action,''))
        label={key:name for name,key in control_options(kind)}.get(target,target or 'Unbound')
    return f'{action} ({label})'

def trigger_options(kind,controller_kinds=()):
    keyboard=[(k.upper(),'key:'+k) for k in 'abcdefghijklmnopqrstuvwxyz0123456789']+[(k.title(),'key:'+k) for k in ('space','shift','ctrl','alt','tab','enter','escape')]+[(k.title()+' Arrow','key:'+k) for k in ('up','down','left','right')]+[(f'F{i}',f'key:f{i}') for i in range(1,13)]+[(k.title()+' Mouse','mouse:'+k) for k in ('left','right','middle')]
    kinds=(kind,) if kind!='Keyboard / Mouse' else tuple(dict.fromkeys(controller_kinds)) or ('Generic',)
    names={}
    for controller_kind in kinds:
        for label,key in control_options(controller_kind):
            labels=names.setdefault(key,[])
            if label not in labels:labels.append(label)
    return [(' / '.join(labels),key) for key,labels in names.items()]+keyboard

class InputCapture:
    """Independent Linux virtual keyboard observation; never grabs input."""
    def __init__(self,output,kbm):
        self.events=[];self.devices=[];self.thread=None;self.stop=threading.Event()
        self.status='Independent capture unavailable; submission timestamps only'
        if not kbm or not sys.platform.startswith('linux'):return
        try:
            import evdev
            from time import time
            self.e=evdev.ecodes;self.offset=monotonic()-time()
            for pad in (output.pad,output.mouse):
                self.devices.append(evdev.InputDevice(pad.device.path))
            self.status='Independent evdev capture: '+', '.join(d.path for d in self.devices)
            self.thread=threading.Thread(target=self.read,daemon=True);self.thread.start()
        except Exception as e:
            self.status='Independent capture unavailable: '+str(e)
            for d in self.devices:d.close()
            self.devices=[]
    def read(self):
        import select
        try:
            while not self.stop.is_set():
                ready,_,_=select.select(self.devices,[],[],.005)
                for device in ready:
                    try:
                        for event in device.read():
                            if event.type==self.e.EV_KEY:
                                self.events.append((event.timestamp()+self.offset,event.code,event.value))
                    except BlockingIOError:pass
        except Exception as e:self.status='Capture interrupted: '+str(e)
    def finish(self):
        if self.thread:
            self.stop.wait(.02);self.stop.set();self.thread.join(timeout=.2)
        for device in self.devices:
            try:device.close()
            except OSError:pass
    def match(self,control,value,event):
        if not control.startswith(('key:','mouse:')):return False
        kind,name=control.split(':',1)
        aliases={'ctrl':'LEFTCTRL','shift':'LEFTSHIFT','alt':'LEFTALT','escape':'ESC'}
        code=getattr(self.e,'BTN_'+name.upper() if kind=='mouse' else 'KEY_'+aliases.get(name,name.upper()),None)
        return event[1]==code and event[2]==int(bool(value))

def analyzer_icon():
    # Dracula foreground, waveform / oscilloscope symbol for input timing tests.
    from PySide6.QtGui import QIcon,QPixmap,QPainter,QPen,QColor,QPainterPath
    pix=QPixmap(40,40);pix.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pix);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen=QPen(QColor('#bd93f9'),2.5,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen);painter.drawRoundedRect(3,5,34,30,4,4)
    path=QPainterPath();path.moveTo(7,22);path.lineTo(12,22);path.lineTo(16,12);path.lineTo(22,29);path.lineTo(27,18);path.lineTo(33,18)
    painter.drawPath(path);painter.end()
    return QIcon(pix)

class StandaloneSimulation:
    def __init__(self,parent,status):
        self.parent=parent
        self.status=status
        self.root=parent.mapping_path.parent/'rl-simulation'
        self.id=None
        self.deadline=0
        self.timer=QTimer(parent)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh)

    def send(self,request):
        import tempfile
        with tempfile.NamedTemporaryFile(mode='w',dir=self.root,delete=False) as f:
            json.dump(request,f)
        os.replace(f.name,self.root/'macro-test.json')

    def start(self,profile,zero_ms,bindings):
        import uuid
        if not sys.platform.startswith('linux'):
            self.status.setText('Standalone RocketSim test requires Linux');return
        try:
            elapsed=float(profile.get('initial_delay',0))
            edges=[]
            for step in validate(profile['steps']):
                if step.control!='Delay':
                    if step.control not in bindings or step.action not in ('press','release'):
                        raise ValueError('RocketSim requires logical PRESS/RELEASE actions: '+step.control)
                    if step.control=='Ball Camera':
                        raise ValueError('Ball Camera is a viewer action, not a physics input')
                    edges.append([elapsed,step.control,step.action=='press'])
                elapsed+=effective_delay(step.delay,step.explicit_delay,zero_ms)
            if not (self.root/'launch.py').is_file() or not (self.root/'.venv/bin/python').is_file():
                raise RuntimeError('Run the main Linux setup script to install RocketSim')
            self.id=uuid.uuid4().hex
            self.send(dict(id=self.id,edges=edges,duration=elapsed))
            self.parent.launch_rocketsim()
            self.deadline=monotonic()+30
            self.timer.start()
            self.status.setText('Waiting for standalone RocketSim')
        except (OSError,ValueError,RuntimeError) as e:
            self.status.setText('RocketSim: '+str(e))

    def refresh(self):
        try:
            data=json.loads((self.root/'macro-test-status.json').read_text())
        except (OSError,ValueError):
            data={}
        if data.get('id')==self.id:
            self.status.setText(data['message'])
            if data['state']=='running':
                self.deadline=monotonic()+30
                return
            self.timer.stop()
            self.id=None
        elif monotonic()>self.deadline:
            self.stop()
            self.status.setText('RocketSim did not acknowledge test; see rl-simulation/launch.log')

    def stop(self):
        if self.id:
            try:self.send(dict(id=self.id,stop=True))
            except OSError as e:self.status.setText('RocketSim stop failed: '+str(e));return
            self.id=None
            self.status.setText('RocketSim test stopped')
        self.timer.stop()

    def shutdown(self):
        self.stop()

class MacroAnalyzer(QDialog):
    def __init__(self,parent,index):
        super().__init__(parent);self.index=index;self.data=None
        self.setWindowTitle('Macro Execution Analyzer');self.resize(1450,650)
        root=QVBoxLayout(self);profile=parent.profiles[index]
        root.addWidget(QLabel(profile['name']+' — '+parent.kind()))
        root.addWidget(QLabel('Run Test sends logical inputs to standalone RocketSim. OS input test is separate; repeating macros run one pass.'))
        self.sim_status=QLabel('RocketSim opens in a separate window when Run Test is pressed.');root.addWidget(self.sim_status)
        self.preview=StandaloneSimulation(parent,self.sim_status)
        self.override_indicator=QLabel(parent.zero_delay_text());self.override_indicator.setStyleSheet(parent.zero_delay_style());root.addWidget(self.override_indicator)
        self.summary=QLabel('Ready');self.summary.setWordWrap(True);root.addWidget(self.summary)
        self.capture_status=QLabel('Independent capture not started');self.capture_status.setWordWrap(True);root.addWidget(self.capture_status)
        self.table=QTableWidget(0,11)
        self.table.setHorizontalHeaderLabels(['Row','Action','Output','Delay (ms)','Effective delay (ms)','Expected timestamp (ms)','Submitted (ms)','OS event (ms)','Error (ms)','Hold (ms)','Result'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);root.addWidget(self.table,1)
        controls=QHBoxLayout();root.addLayout(controls)
        self.test=QPushButton('Run Test');self.test.clicked.connect(self.start);controls.addWidget(self.test)
        self.os_test=QPushButton('Test OS Output');self.os_test.clicked.connect(self.start_os);controls.addWidget(self.os_test)
        stop=QPushButton('Stop');stop.clicked.connect(self.stop_test);controls.addWidget(stop)
        copy=QPushButton('Copy Results');copy.clicked.connect(self.copy);controls.addWidget(copy)
        close=QPushButton('Close');close.clicked.connect(self.reject);controls.addWidget(close)
        for button in (self.test,self.os_test,stop,copy,close):
            button.setAutoDefault(False);button.setDefault(False);button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.expected=[];elapsed=0.0
        zero_delay=parent.zero_delay_ms if parent.zero_delay_enabled else 0.0
        self.programmed_duration=0.0
        for row,step in enumerate(validate(profile['steps']),1):
            if step.control!='Delay':self.expected.append((row,step.control,step.action,elapsed,step.delay,effective_delay(step.delay,step.explicit_delay,zero_delay)))
            self.programmed_duration+=step.delay
            elapsed+=effective_delay(step.delay,step.explicit_delay,zero_delay)
        self.duration=elapsed
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh);self.refresh()
    def start(self):
        parent=self.parent()
        if parent.worker and parent.worker.is_alive():return
        self.preview.start(parent.profiles[self.index],parent.zero_delay_ms if parent.zero_delay_enabled else 0.0,ACTIONS)
    def stop_test(self):
        self.preview.stop();self.parent().cancel('analyzer Stop button')
    def start_os(self):
        self.preview.stop()
        parent=self.parent()
        if parent.worker and parent.worker.is_alive():return
        self.data={'submitted':[],'suppressed':{},'done':False,'capture':None}
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        parent.play(self.index,self.data)
        if not parent.worker or not parent.worker.is_alive():
            if not self.data['done']:self.data.update(done=True,result=parent.status.text())
        self.timer.start(100);self.refresh()
    def refresh(self):
        data=self.data or {};submitted={x[0]:x for x in list(data.get('submitted',[]))}
        capture=data.get('capture');origin=data.get('origin')
        events=list(capture.events) if capture else []
        used=set();held={};errors=[];matched=0
        self.table.setRowCount(len(self.expected))
        for i,(row,action,edge,expected,programmed,effective) in enumerate(self.expected):
            item=submitted.get(row);output='';sent=None;observed=None;hold=None;result='Pending'
            if item:
                _,output,value,sent=item;result='Submitted only'
                if capture and origin is not None:
                    for j,event in enumerate(events):
                        if j in used or event[0]<origin-.002:continue
                        if capture.match(output,value,event):
                            observed=(event[0]-origin)*1000;used.add(j);matched+=1;result='OS detected';break
                    if observed is None and data.get('done') and capture.status.startswith('Independent evdev capture'):result='Not detected'
                stamp=observed if observed is not None else sent
                key=(output,observed is not None)
                if value:held[key]=stamp
                elif key in held:hold=stamp-held.pop(key)
                errors.append(abs(stamp-expected))
            elif row in data.get('suppressed',{}):result='Preserved physical input';output=data['suppressed'][row]
            elif data.get('done'):result='Not submitted'
            stamp=observed if observed is not None else sent
            fmt=lambda v: '' if v is None else f'{v:.3f}'
            values=(str(row),self.parent().action_label(action)+' '+edge,output,fmt(programmed),fmt(effective),fmt(expected),fmt(sent),fmt(observed),fmt(None if stamp is None else stamp-expected),fmt(hold),result)
            for col,value in enumerate(values):
                cell=QTableWidgetItem(value);cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable);self.table.setItem(i,col,cell)
                if col in (3,4) and programmed!=effective:
                    from PySide6.QtGui import QColor
                    cell.setForeground(QColor('#50fa7b'))
                    font=cell.font();font.setBold(True);cell.setFont(font)
        self.capture_status.setText(capture.status if capture else 'Independent capture not started')
        self.summary.setText(f'Programmed: {self.programmed_duration:.3f} ms | Effective: {self.duration:.3f} ms | Submitted: {len(submitted)}/{len(self.expected)} | OS matched: {matched}/{len(self.expected)} | Preserved: {len(data.get("suppressed",{}))} | Max measured/submitted error: '+(f'{max(errors):.3f} ms' if errors else '—')+' | '+data.get('result','Running' if self.data else 'Ready'))
        self.test.setEnabled(not self.data or data.get('done',False));self.os_test.setEnabled(self.test.isEnabled())
        if data.get('done'):self.timer.stop()
    def copy(self):
        lines=[self.override_indicator.text(),self.summary.text(),self.capture_status.text()]
        lines.append('\t'.join(self.table.horizontalHeaderItem(i).text() for i in range(self.table.columnCount())))
        for row in range(self.table.rowCount()):
            lines.append('\t'.join(self.table.item(row,col).text() for col in range(self.table.columnCount())))
        QApplication.clipboard().setText('\n'.join(lines))
    def keyPressEvent(self,event):
        if self.data and not self.data.get('done'):
            event.accept();return
        super().keyPressEvent(event)
    def done(self,result):
        if self.data and not self.data.get('done'):self.parent().cancel('analyzer closed')
        self.preview.shutdown();self.timer.stop();super().done(result)

class DashboardHeaderCell(QWidget):
    """Render an in-table heading with the actual dashboard header's Qt style."""
    def __init__(self,header,column,label):
        super().__init__()
        self.header=header
        self.column=column
        self.label=label
        self.setAccessibleName(label)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    def paintEvent(self,event):
        from PySide6.QtGui import QPainter
        from PySide6.QtWidgets import QStyle,QStyleOptionHeader
        option=QStyleOptionHeader()
        option.initFrom(self.header)
        option.rect=self.rect()
        option.orientation=Qt.Orientation.Horizontal
        option.section=self.column
        option.text=self.label
        option.textAlignment=self.header.defaultAlignment()
        option.position=(QStyleOptionHeader.SectionPosition.Beginning if self.column==0 else QStyleOptionHeader.SectionPosition.End if self.column==self.header.count()-1 else QStyleOptionHeader.SectionPosition.Middle)
        painter=QPainter(self)
        painter.setFont(self.header.font())
        self.header.style().drawControl(QStyle.ControlElement.CE_Header,option,painter,self.header)
        painter.end()

class Window(QWidget):
    finished=Signal(str)
    test_progress=Signal(str)
    def __init__(self):
        super().__init__();self.setWindowTitle('RL Macro');self.resize(980,630)
        pygame.init();pygame.joystick.init()
        from pygame._sdl2 import controller
        self.sdl=controller;controller.init()
        from trigger_input import GlobalTriggers
        self.global_triggers=GlobalTriggers()
        self.devices={};self.pads={};self.previous=set();self.stop=threading.Event();self.worker=None
        self.playing_trigger=None
        self.playing_mode='once'
        self.playing_kbm=False;self.playing_analysis=False;self.cancel_reason=None
        self.hid_session=None;self.hid_path=None;self.session_attempted=None;self.hid_prepare_pending=False
        self.kbm_session=None;self.kbm_error=None
        self.finished.connect(self.done)
        self.test_progress.connect(self.show_test_progress)
        storage=Path(os.environ.get('RL_MACRO_HOME') or (Path(sys.executable).resolve().parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent))
        self.mapping_path=storage/'dashboard.json'
        self.macros_dir=storage/'macros'
        legacy=Path.home()/'.rl-macro-dashboard.json'
        if not self.mapping_path.exists() and legacy.is_file():
            import shutil
            storage.mkdir(parents=True,exist_ok=True)
            old_macros=Path.home()/'.local/share/rl-macro/macros'
            if old_macros.resolve()!=self.macros_dir.resolve() and old_macros.is_dir():
                self.macros_dir.mkdir(parents=True,exist_ok=True)
                for item in old_macros.glob('*.json'):
                    if not (self.macros_dir/item.name).exists():shutil.copy2(item,self.macros_dir/item.name)
            shutil.copy2(legacy,self.mapping_path)
        self.action_mapping=dict(ACTIONS);self.keyboard_mapping=dict(KEYBOARD)
        self.profiles=[];self.assignments={};self.turbo_assignments={};self.turbo_test=None;self.turbo_last_publish=0;self.turbo_blocked=set();self.presets_removed=True
        self.macro_files=[];self.storage_error=None;self.preset_files=[];self.custom_count=0
        self.preferred_device='kbm'
        self.zero_delay_enabled=False;self.zero_delay_ms=1.0
        self.preserve_held_inputs=True;self.physical_active=frozenset();self.previous_turbo=set()
        data={};startup_warnings=[]
        try:
            self.macros_dir.mkdir(parents=True,exist_ok=True)
            data=json.loads(self.mapping_path.read_text(encoding='utf-8')) if self.mapping_path.exists() else {}
            self.preferred_device=data.get('selected_device','kbm')
            self.preserve_held_inputs=data.get('preserve_held_inputs',True) is True
            try:
                self.zero_delay_ms=zero_delay_value(data.get('zero_delay_ms',1.0))
                self.zero_delay_enabled=data.get('zero_delay_enabled',False) is True
            except (ValueError,TypeError,OverflowError):
                startup_warnings.append('Invalid zero-delay setting; using disabled, 1 ms')
            self.action_mapping=data.get('controller',dict(ACTIONS));self.keyboard_mapping=data.get('keyboard',dict(KEYBOARD))
            self.assignments=data.get('assignments',{})
            self.turbo_assignments=data.get('turbo_assignments',{})
            self.migrate_turbo_config(data.get('turbo_config_version',0))
            if 'macro_files' in data:
                remap={}
                for old_index,name in enumerate(data['macro_files']):
                    if not isinstance(name,str) or Path(name).name!=name or not name.endswith('.json'):
                        startup_warnings.append('Invalid macro filename: '+str(name));continue
                    target=self.macros_dir/name
                    if not target.is_file():
                        startup_warnings.append('Missing custom macro: '+name);continue
                    try:
                        profile=json.loads(target.read_text(encoding='utf-8'))
                        validate(profile['steps'])
                        remap[str(old_index)]=str(len(self.profiles))
                        self.profiles.append(profile);self.macro_files.append(name)
                    except (OSError,ValueError,TypeError,KeyError) as e:
                        startup_warnings.append(name+': '+str(e))
                self.assignments={device:{remap[k]:v for k,v in entries.items() if k in remap}
                                  for device,entries in self.assignments.items()}
                if startup_warnings and self.mapping_path.exists():
                    backup=self.mapping_path.with_name(self.mapping_path.name+'.missing-macros.bak')
                    if not backup.exists():
                        import shutil
                        shutil.copy2(self.mapping_path,backup)
            else:
                self.profiles=data.get('profiles',[])
                if self.mapping_path.exists():
                    backup=self.mapping_path.with_name(self.mapping_path.name+'.pre-macros-migration.bak')
                    if not backup.exists():
                        import shutil
                        shutil.copy2(self.mapping_path,backup)
            known=set(self.macro_files)
            for path in sorted(self.macros_dir.glob('*.json')):
                if path.name in known:continue
                try:
                    profile=json.loads(path.read_text(encoding='utf-8'))
                    validate(profile['steps'])
                    if profile in self.profiles:continue
                    while len(self.macro_files)<len(self.profiles):self.macro_files.append(None)
                    self.macro_files.append(path.name);self.profiles.append(profile)
                except (OSError,ValueError,TypeError,KeyError) as e:
                    startup_warnings.append(path.name+': '+str(e))
        except (OSError,ValueError,TypeError,KeyError) as e:
            self.storage_error=str(e)
        self.custom_count=len(self.profiles)
        # Last accepted disk content, separate from the editable in-memory profiles.
        self.macro_disk={name:json.dumps(profile,sort_keys=True) for name,profile in zip(self.macro_files,self.profiles) if name is not None}
        self.macro_errors=None
        # Presets load independently, even when private storage is unavailable.
        preset_root=Path(__file__).resolve().parent/'presets'
        for path in sorted(preset_root.glob('*/*.json')):
            try:
                profile=json.loads(path.read_text(encoding='utf-8'))
                validate(profile['steps'])
                self.preset_files.append(path.relative_to(preset_root).as_posix());self.profiles.append(profile)
            except (OSError,ValueError,TypeError,KeyError) as e:
                startup_warnings.append(path.name+': '+str(e))
        for device,entries in data.get('preset_assignments',{}).items():
            cfg=self.assignments.setdefault(device,{})
            for j,name in enumerate(self.preset_files):
                legacy=name.split('/')[-1]
                if name in entries:cfg[str(self.custom_count+j)]=entries[name]
                elif name.startswith('controller/') and device!='kbm' and legacy in entries:cfg[str(self.custom_count+j)]=entries[legacy]
        for warning in startup_warnings:print('Macro startup: '+warning,file=sys.stderr)
        root=QVBoxLayout(self);root.setSpacing(12)
        from PySide6.QtGui import QPixmap
        title=QLabel('RL MACRO');title.setStyleSheet('font-size:26px;font-weight:bold;color:#bd93f9')
        banner=QPixmap(str(Path(__file__).resolve().parent/'assets'/'rl-macro-banner.svg'))
        if not banner.isNull():
            title.setPixmap(banner.scaledToHeight(126,Qt.TransformationMode.SmoothTransformation))
            title.setAlignment(Qt.AlignmentFlag.AlignCenter)
            title.setAccessibleName('RL Macro — Controller and KBM Macro Editor')
        root.addWidget(title)
        ban_warning=QLabel('ACCOUNT BAN WARNING: Using RL Macro with Rocket League while Easy Anti-Cheat (EAC) is enabled may result in an account ban. Do not use RL Macro with EAC enabled. Offline testing only; disabling EAC does not guarantee protection from enforcement.')
        ban_warning.setWordWrap(True)
        ban_warning.setStyleSheet('QLabel { color:#ffb86c; background:#342b32; border:1px solid #ffb86c; border-radius:4px; padding:8px; font-weight:bold; }')
        root.addWidget(ban_warning)
        self.device=LimitedComboBox();self.device.addItem('Keyboard / Mouse','kbm');root.addWidget(self.device)
        bar=QHBoxLayout()
        b=QPushButton('Rocket League Bindings');b.clicked.connect(self.map_actions);bar.addWidget(b,1)
        b=QPushButton('Execution Settings');b.clicked.connect(self.execution_settings);bar.addWidget(b,1)
        if sys.platform.startswith('linux'):
            b=QPushButton('Launch RocketSim');b.clicked.connect(self.launch_rocketsim);bar.addWidget(b,1)
        root.addLayout(bar)
        self.zero_delay_indicator=QLabel();root.addWidget(self.zero_delay_indicator);self.update_zero_delay_indicator()
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['Enabled','Macro','Trigger','Actions'])
        header=self.table.horizontalHeader()
        header.setSectionResizeMode(0,QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2,QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(3,QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0,90)
        self.table.setColumnWidth(2,250)
        self.table.setColumnWidth(3,124)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.verticalHeader().hide();root.addWidget(self.table,1)
        self.status=QLabel('Ready');root.addWidget(self.status)
        if self.save_state() and startup_warnings:
            self.status.setText('Loaded presets; '+str(len(startup_warnings))+' macro warning(s) — see launch.log')
        self.device.currentIndexChanged.connect(self.remember_device)
        self.device.currentIndexChanged.connect(self.rebuild)
        self.device.currentIndexChanged.connect(self.hid_selection_changed)
        self.poll();self.rebuild()
        self.timer=QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(10)
        QTimer.singleShot(0,self.prepare_kbm_session)
        QTimer.singleShot(0,self.prepare_hid_session)
        self.macro_watch=QTimer(self)
        self.macro_watch.timeout.connect(self.refresh_macro_files)
        self.macro_watch.start(500)
    def read_macro_file(self,path):
        profile=json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(profile,dict) or not isinstance(profile.get('name'),str) or not profile['name'].strip() or not isinstance(profile.get('steps'),list):
            raise ValueError('Expected a macro name and steps list')
        validate(profile['steps'])
        repeat_bounds(profile)
        delay=float(profile.get('initial_delay',0))
        if not math.isfinite(delay) or not 0<=delay<=60000:raise ValueError('Invalid initial delay')
        return profile
    def refresh_macro_files(self):
        if self.storage_error or QApplication.activeModalWidget() is not None or (self.worker and self.worker.is_alive()):
            return
        try:
            paths={p.name:p for p in self.macros_dir.glob('*.json') if p.is_file()}
            parsed={};errors=[]
            for name,path in paths.items():
                try:parsed[name]=self.read_macro_file(path)
                except (OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError) as e:errors.append(name+': '+str(e))
            old_names=list(self.macro_files)
            old_profiles=list(self.profiles[:self.custom_count])
            if len(old_names)!=len(old_profiles):return
            new_names=[];new_profiles=[];remap={}
            missing=[n for n in old_names if n not in paths]
            added=set(parsed)-set(old_names)
            # A unique identical replacement is treated as a rename.
            renames={}
            for name in missing:
                matches=[n for n in added if json.dumps(parsed[n],sort_keys=True)==self.macro_disk.get(name)]
                if len(matches)==1 and sum(self.macro_disk.get(m)==self.macro_disk.get(name) for m in missing)==1:
                    renames[name]=matches[0];added.remove(matches[0])
            for i,(name,profile) in enumerate(zip(old_names,old_profiles)):
                target=renames.get(name,name)
                if target not in paths:continue
                disk=parsed.get(target)
                baseline=self.macro_disk.get(name)
                if disk is not None and json.dumps(profile,sort_keys=True)!=baseline and profile!=disk:
                    errors.append(name+': conflicting local and external edits; disk retained')
                remap[str(i)]=str(len(new_names))
                new_names.append(target);new_profiles.append(disk if disk is not None else profile)
            for name in sorted(added):
                new_names.append(name);new_profiles.append(parsed[name])
            changed=new_names!=old_names or new_profiles!=old_profiles
            for name,profile in parsed.items():
                self.macro_disk[name]=json.dumps(profile,sort_keys=True)
            if changed:
                old_count=self.custom_count
                self.profiles=new_profiles+self.profiles[old_count:]
                self.custom_count=len(new_names);self.macro_files=new_names
                self.assignments={device:{(remap[k] if int(k)<old_count else str(int(k)-old_count+self.custom_count)):v for k,v in entries.items() if int(k)>=old_count or k in remap} for device,entries in self.assignments.items()}
                self.save_state()
                self.rebuild(cancel_playback=False)
                self.status.setText('Custom macros synchronized from disk')
            self.macro_disk={n:v for n,v in self.macro_disk.items() if n in self.macro_files}
            warning='; '.join(errors)
            if warning and warning!=self.macro_errors:self.status.setText('Macro file warning: '+warning)
            self.macro_errors=warning
        except (OSError,ValueError,TypeError,KeyError) as e:
            self.status.setText('Macro synchronization failed: '+str(e))
    def launch_rocketsim(self):
        import subprocess
        root=self.mapping_path.parent/'rl-simulation'
        if not (root/'launch.py').is_file() or not (root/'.venv/bin/python').is_file():
            QMessageBox.warning(self,'RocketSim','Run the main Linux setup script to install RocketSim.');return
        if not self.save_state():return
        try:
            with (root/'launch.log').open('a') as log:
                runtime=Path(__file__).resolve().parent/'rocketsim_launch.py'
                subprocess.Popen([str(root/'.venv/bin/python'),'-u',str(runtime if runtime.is_file() else root/'launch.py')],cwd=root,env=dict(os.environ,RL_MACRO_HOME=str(root.parent),TMPDIR=str(root/'tmp'),XDG_CACHE_HOME=str(root/'cache'),XDG_CONFIG_HOME=str(root),XDG_DATA_HOME=str(root/'data'),XDG_STATE_HOME=str(root/'state'),__GL_SHADER_DISK_CACHE_PATH=str(root/'cache/nvidia')),stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            self.status.setText('RocketSim launch requested — see rl-simulation/launch.log')
        except OSError as e:
            QMessageBox.warning(self,'RocketSim',str(e))
    def prepare_kbm_session(self):
        if self.kbm_session is not None:return
        try:
            from kbm_output import KeyboardOutput
            self.kbm_session=KeyboardOutput();self.kbm_error=None
        except Exception as e:
            self.kbm_error=str(e);self.status.setText('Keyboard/mouse initialization failed: '+str(e))
    def save_state(self):
        if self.storage_error:
            self.status.setText('Macro storage error: '+self.storage_error)
            return False
        try:
            import uuid
            self.macros_dir.mkdir(parents=True,exist_ok=True)
            # Stable filenames are independent of editable names and row order.
            old_files=list(self.macro_files)
            filenames=list(old_files[:self.custom_count])
            while len(filenames)<self.custom_count:
                profile=self.profiles[len(filenames)]
                slug=''.join(c if c.isalnum() or c in '-_' else '-' for c in profile.get('name','macro')).strip('-')[:80] or 'macro'
                filenames.append(slug+'-'+uuid.uuid4().hex[:12]+'.json')
            for i,name in enumerate(filenames):
                if name is None:filenames[i]='macro-'+uuid.uuid4().hex[:12]+'.json'
            pending=[]
            for name,profile in zip(filenames,self.profiles[:self.custom_count]):
                target=self.macros_dir/name
                canonical_content=json.dumps(profile,sort_keys=True)
                baseline=self.macro_disk.get(name)
                if baseline==canonical_content:continue
                if target.exists():
                    disk=json.dumps(self.read_macro_file(target),sort_keys=True)
                    if disk!=baseline and disk!=canonical_content:
                        raise ValueError('External macro edit conflict: '+name+'; disk was not overwritten')
                    if disk==canonical_content:
                        self.macro_disk[name]=disk;continue
                elif baseline is not None:
                    raise ValueError('Macro removed externally: '+name)
                pending.append((target,name,profile,canonical_content))
            for target,name,profile,canonical_content in pending:
                tmp=target.with_suffix('.tmp')
                tmp.write_text(json.dumps(profile,indent=2,ensure_ascii=False)+'\n',encoding='utf-8');tmp.replace(target)
                self.macro_disk[name]=canonical_content
            tmp=self.mapping_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(selected_device=self.preferred_device,zero_delay_enabled=self.zero_delay_enabled,zero_delay_ms=self.zero_delay_ms,preserve_held_inputs=self.preserve_held_inputs,controller=self.action_mapping,keyboard=self.keyboard_mapping,macro_files=filenames,turbo_assignments=self.turbo_assignments,turbo_config_version=1,assignments={device:{k:v for k,v in entries.items() if int(k)<self.custom_count} for device,entries in self.assignments.items()},preset_assignments={device:{name:entries[str(self.custom_count+j)] for j,name in enumerate(self.preset_files) if str(self.custom_count+j) in entries} for device,entries in self.assignments.items()}),indent=2),encoding='utf-8');tmp.replace(self.mapping_path)
            self.macro_files=filenames
            return True
        except (OSError,ValueError,TypeError) as e:
            self.status.setText('Configuration save failed: '+str(e))
            return False
    def remember_device(self,*args):
        self.preferred_device=self.device_key()
        self.save_state()
    def dashboard_trigger_options(self):
        kinds=tuple(family(j.get_name()) for j in self.devices.values())
        return trigger_options(self.kind(),kinds)
    def kind(self):
        j=self.devices.get(self.device.currentData())
        return family(j.get_name()) if j else 'Keyboard / Mouse'
    def action_label(self,action):
        return action_label(action,self.kind(),self.action_mapping,self.keyboard_mapping)
    def device_key(self):
        j=self.devices.get(self.device.currentData())
        return j.get_guid() if j else 'kbm'
    def zero_delay_text(self):
        return f'GLOBAL ZERO-DELAY OVERRIDE: ON — 0.000 ms → {self.zero_delay_ms:.3f} ms' if self.zero_delay_enabled else 'GLOBAL ZERO-DELAY OVERRIDE: OFF — 0.000 ms remains 0.000 ms'
    def zero_delay_style(self):
        return 'color:#50fa7b;background:#44475a;font-weight:bold;padding:6px;border:1px solid #50fa7b;border-radius:4px' if self.zero_delay_enabled else 'color:#bfbfbf;padding:6px'
    def update_zero_delay_indicator(self):
        self.zero_delay_indicator.setText(self.zero_delay_text());self.zero_delay_indicator.setStyleSheet(self.zero_delay_style())
    def execution_settings(self):
        dialog=QDialog(self);dialog.setWindowTitle('Macro Execution Settings')
        layout=QVBoxLayout(dialog)
        enabled=QCheckBox('Override all 0 ms command delays');enabled.setChecked(self.zero_delay_enabled);layout.addWidget(enabled)
        preserve=QCheckBox('Preserve Physically Held Inputs');preserve.setChecked(self.preserve_held_inputs);layout.addWidget(preserve)
        hint=QLabel('During keyboard/mouse playback, skip a complete macro press/release pair when its physical input is already held. Preserve every programmed delay.');hint.setWordWrap(True);layout.addWidget(hint)
        form=QFormLayout();layout.addLayout(form)
        interval=QDoubleSpinBox();interval.setDecimals(3);interval.setRange(0,100);interval.setSingleStep(0.1);interval.setSuffix(' ms');interval.setValue(self.zero_delay_ms);interval.setEnabled(enabled.isChecked());enabled.toggled.connect(interval.setEnabled)
        form.addRow('Zero-delay interval',interval)
        note=QLabel('Applies to every 0.000 ms command delay, including older macros with an omitted delay. Nonzero delays and the separate initial delay are unchanged. Takes effect on the next playback.');note.setWordWrap(True);layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec():
            old=(self.zero_delay_enabled,self.zero_delay_ms,self.preserve_held_inputs)
            self.zero_delay_enabled=enabled.isChecked();self.zero_delay_ms=interval.value();self.preserve_held_inputs=preserve.isChecked()
            if not self.save_state():self.zero_delay_enabled,self.zero_delay_ms,self.preserve_held_inputs=old
            else:self.status.setText('Execution settings saved')
            self.update_zero_delay_indicator()
    def map_actions(self):
        self.cancel();dialog=GameBindings(self,self.kind(),self.action_mapping,self.keyboard_mapping)
        if dialog.exec():
            self.action_mapping=dialog.controller;self.keyboard_mapping=dialog.keyboard;self.save_state();self.rebuild()
    def preset_visible(self,i):
        if i<self.custom_count:return True
        mode='kbm' if self.kind()=='Keyboard / Mouse' else 'controller'
        return self.preset_files[i-self.custom_count].startswith(mode+'/')
    def rebuild(self,*args,cancel_playback=True):
        self.previous=set();self.previous_turbo=set()
        if cancel_playback:self.cancel('dashboard rebuild or device selection change')
        self.table.clearSpans();self.table.clearContents()
        for row in range(self.table.rowCount()):self.table.setRowHeight(row,36)
        visible=[i for i in range(self.custom_count,len(self.profiles)) if self.preset_visible(i)]
        self.table.setRowCount(self.custom_count+len(visible)+2+1+3+len(self.turbo_config()))
        cfg=self.assignments.setdefault(self.device_key(),{})
        display_row=0
        for label,indices in [('Preset Macros',visible),('Custom Macros',range(self.custom_count))]:
            header=QTableWidgetItem(label);header.setFlags(Qt.ItemFlag.ItemIsEnabled)
            from PySide6.QtGui import QColor
            header.setForeground(QColor('#bd93f9'))
            font=header.font();font.setBold(True);header.setFont(font)
            self.table.setSpan(display_row,0,1,4);self.table.setItem(display_row,0,header)
            display_row+=1
            for i in indices:
                self.build_macro_row(display_row,i,self.profiles[i],cfg)
                display_row+=1
        self.dashboard_button_row(display_row,[('Create custom macro',self.custom),('Import macro',self.import_profile),('Convert AMC',self.convert_amc),('Stop',self.cancel)])
        self.build_turbo(display_row+1)
    def dashboard_button_row(self,row,buttons):
        cell=QWidget();layout=QHBoxLayout(cell);layout.setContentsMargins(4,2,4,2);layout.setSpacing(5)
        for label,handler in buttons:
            button=QPushButton(label);button.clicked.connect(handler);layout.addWidget(button,1)
        self.table.setSpan(row,0,1,4);self.table.setCellWidget(row,0,cell)
        self.table.setRowHeight(row,max(36,cell.sizeHint().height()))
    def build_turbo(self,row):
        from PySide6.QtGui import QColor
        item=QTableWidgetItem('Turbo');item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setForeground(QColor('#bd93f9'))
        font=item.font();font.setBold(True);item.setFont(font)
        self.table.setSpan(row,0,1,4);self.table.setItem(row,0,item);row+=1
        cfg=self.turbo_config()
        for col,label in enumerate(('Enabled','Action','Trigger','Actions')):
            self.table.setCellWidget(row,col,DashboardHeaderCell(self.table.horizontalHeader(),col,label))
        self.table.setRowHeight(row,self.table.horizontalHeader().sizeHint().height())
        row+=1
        for action,entry in cfg.items():
            check=self.enabled_checkbox(bool(entry.get('enabled',False)))
            check.toggled.connect(lambda v,e=entry:self.change_turbo(e,'enabled',v))
            self.table.setCellWidget(row,0,self.center_enabled_checkbox(check))
            item=QTableWidgetItem(self.action_label(action));item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row,1,item)
            combo=LimitedComboBox();combo.addItem('-- (Unbind)','')
            for label,key in self.dashboard_trigger_options():combo.addItem(label,key)
            combo.setCurrentIndex(max(0,combo.findData(entry.get('trigger',''))))
            combo.currentIndexChanged.connect(lambda _,e=entry,c=combo:self.change_turbo(e,'trigger',c.currentData()))
            self.table.setCellWidget(row,2,combo)
            cell=QWidget();layout=QHBoxLayout(cell);layout.setContentsMargins(4,0,4,0);layout.setSpacing(5);layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            edit=self.dashboard_icon_button('✎');edit.setAccessibleName('Edit turbo '+action);edit.setToolTip('Edit turbo delay');edit.clicked.connect(lambda _,a=action,e=entry:self.edit_turbo(a,e));layout.addWidget(edit)
            test=self.dashboard_icon_button();test.setIcon(analyzer_icon());test.setIconSize(QSize(20,20));test.setAccessibleName('Test turbo');test.setToolTip('Test turbo / RocketSim');test.clicked.connect(lambda _,a=action,e=entry:self.test_turbo(a,e))
            remove=self.dashboard_icon_button('✕');remove.setAccessibleName('Remove turbo '+action);remove.setToolTip('Remove turbo action')
            remove.setStyleSheet('QPushButton { padding:0px; color:#ff5555; font-weight:bold; } QPushButton:hover { background:#ff5555; color:#282a36; }')
            remove.clicked.connect(lambda _,a=action:self.remove_turbo(a));layout.addWidget(remove);layout.addWidget(test)
            self.table.setCellWidget(row,3,cell);row+=1
        self.dashboard_button_row(row,[('Add Turbo',self.add_turbo_dialog)])
    def add_turbo_dialog(self):
        cfg=self.turbo_config()
        available=[action for action in ACTIONS if action not in cfg]
        if not available:
            QMessageBox.information(self,'Add Turbo','All available actions already have a turbo entry.');return
        dialog=QDialog(self);dialog.setWindowTitle('Add Turbo');dialog.setMinimumWidth(360)
        root=QVBoxLayout(dialog);form=QFormLayout();root.addLayout(form)
        selector=LimitedComboBox();selector.addItem('Select action…',None)
        for action in available:selector.addItem(self.action_label(action),action)
        form.addRow('Action',selector)
        delay=QDoubleSpinBox();delay.setDecimals(3);delay.setRange(1,60000);delay.setSuffix(' ms');delay.setMinimumWidth(150);delay.setValue(DEFAULT_TURBO_DELAY)
        form.addRow('Delay',delay)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        save=buttons.button(QDialogButtonBox.StandardButton.Save);save.setEnabled(False)
        selector.currentIndexChanged.connect(lambda _:save.setEnabled(selector.currentData() is not None))
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);root.addWidget(buttons)
        if dialog.exec() and selector.currentData() is not None:self.add_turbo(selector.currentData(),delay.value())
    def edit_turbo(self,action,entry):
        dialog=QDialog(self);dialog.setWindowTitle('Edit Turbo — '+self.action_label(action));dialog.setMinimumWidth(360)
        root=QVBoxLayout(dialog);form=QFormLayout();root.addLayout(form)
        delay=QDoubleSpinBox();delay.setDecimals(3);delay.setRange(1,60000);delay.setSuffix(' ms');delay.setMinimumWidth(150);delay.setValue(float(entry.get('delay',DEFAULT_TURBO_DELAY)))
        form.addRow('Delay',delay)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);root.addWidget(buttons)
        if dialog.exec():
            previous=dict(entry)
            if getattr(self,'playing_turbo',False):self.cancel('turbo settings changed')
            entry['delay']=delay.value()
            if not self.save_state():entry.clear();entry.update(previous)
    def dashboard_icon_button(self,text=''):
        button=QPushButton(text);button.setFixedSize(32,28)
        button.setStyleSheet('QPushButton { padding:0px; }')
        return button
    def center_enabled_checkbox(self,check):
        cell=QWidget();layout=QHBoxLayout(cell);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        layout.addWidget(check,0,Qt.AlignmentFlag.AlignCenter)
        return cell
    def enabled_checkbox(self,checked):
        check=QCheckBox();check.setChecked(checked)
        mark=(Path(__file__).resolve().parent/'assets'/'enabled-check.svg').as_posix()
        check.setStyleSheet('QCheckBox::indicator { width:18px; height:18px; border:2px solid #bd93f9; border-radius:4px; background:#282a36; } QCheckBox::indicator:unchecked:hover { border-color:#8be9fd; background:#44475a; } QCheckBox::indicator:checked { background:#50fa7b; border-color:#50fa7b; image:url("'+mark+'"); } QCheckBox::indicator:checked:hover { border-color:#8be9fd; }')
        return check
    def add_turbo(self,action,delay=DEFAULT_TURBO_DELAY):
        cfg=self.turbo_config()
        if action not in ACTIONS or action in cfg:return
        cfg[action]={'enabled':False,'trigger':'','delay':delay}
        if not self.save_state():cfg.pop(action);return
        self.rebuild()
    def remove_turbo(self,action):
        cfg=self.turbo_config()
        if action not in cfg:return
        if QMessageBox.question(self,'Remove turbo',f'Remove "{action}" and its turbo settings?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.cancel('turbo action removed')
        previous=dict(cfg);cfg.pop(action)
        if not self.save_state():cfg.clear();cfg.update(previous);return
        self.rebuild()
    def change_turbo(self,entry,key,value):
        if getattr(self,'playing_turbo',False):self.cancel('turbo settings changed')
        self.change(entry,key,value)
    def migrate_turbo_config(self,version):
        cfg=self.turbo_config()
        if version!=1:
            # Legacy dashboard generated disabled, unbound rows with a 50 ms delay.
            for action,entry in list(cfg.items()):
                if not entry.get('enabled') and not entry.get('trigger') and entry.get('delay',50)==50:
                    del cfg[action]
    def turbo_config(self):
        """Use one explicit Turbo profile across input-device selections."""
        if not isinstance(self.turbo_assignments,dict):self.turbo_assignments={}
        cfg=self.turbo_assignments.get('systemwide')
        if not isinstance(cfg,dict):
            cfg={}
            for device,entries in self.turbo_assignments.items():
                if device=='systemwide' or not isinstance(entries,dict):continue
                for action,entry in entries.items():
                    if action in ACTIONS and isinstance(entry,dict):cfg.setdefault(action,entry)
            self.turbo_assignments['systemwide']=cfg
        for action,entry in list(cfg.items()):
            if action not in ACTIONS or not isinstance(entry,dict):del cfg[action]
        return cfg
    def play_turbo(self,action,entry):
        if self.worker and self.worker.is_alive():return
        kbm=self.kind()=='Keyboard / Mouse'
        try:
            delay=float(entry.get('delay',DEFAULT_TURBO_DELAY))
            if not math.isfinite(delay) or not 1<=delay<=60000:raise ValueError('Invalid turbo delay')
            source=validate([dict(control=action,action=edge,delay=delay) for edge in ('press','release')])
            if kbm:
                target=self.keyboard_mapping.get(action,'')
                if not target.startswith(('key:','mouse:')):raise ValueError('Unbound action: '+action)
                steps=[Step(target,int(bool(x.value)),x.delay,explicit_delay=True) for x in source]
                path=None
            else:
                path=self.selected_hid_path()
                if not path:raise RuntimeError('Controller output unavailable')
                target=signed_binding(action,self.action_mapping.get(action,''))
                steps=[resolve_step(x,target,ACTIONS[action]) for x in source]
        except Exception as e:self.status.setText('Turbo: '+str(e));return
        self.playing_kbm=kbm;self.playing_analysis=False;self.playing_turbo=True
        self.playing_mode='held';self.playing_trigger=entry['trigger'];self.playing_index=None
        self.cancel_reason=None;self.stop.clear()
        self.worker=threading.Thread(target=self.run,args=(steps,0,kbm,path,0,'Turbo: '+action,source,None,0,1),daemon=True)
        self.status.setText('Turbo: '+action);self.worker.start()
    def publish_turbo(self,active,force=False):
        root=self.mapping_path.parent/'rl-simulation'
        if not root.is_dir():return
        now=monotonic()
        if not force and now-self.turbo_last_publish<.025:return
        self.turbo_last_publish=now
        self.turbo_blocked.intersection_update(active)
        cfg=self.turbo_config()
        wanted={}
        for action,entry in cfg.items():
            trigger=entry.get('trigger')
            if action in ACTIONS and action!='Ball Camera' and entry.get('enabled') and trigger in active and trigger not in self.turbo_blocked:
                wanted[action]=entry.get('delay',DEFAULT_TURBO_DELAY)
        test_id=None
        if self.turbo_test:
            test_id,action,entry=self.turbo_test
            trigger=entry.get('trigger')
            if trigger and trigger in active and trigger not in self.turbo_blocked and action!='Ball Camera':
                wanted[action]=entry.get('delay',DEFAULT_TURBO_DELAY)
        try:
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w',dir=root,delete=False) as f:
                json.dump(dict(stamp=now,actions=wanted,raw=sorted(active),test=test_id),f)
            os.replace(f.name,root/'turbo-input.json')
        except OSError as e:self.status.setText('Turbo simulator bridge: '+str(e))
    def test_turbo(self,action,entry):
        if action=='Ball Camera':
            QMessageBox.information(self,'Turbo Test','Ball Camera is a viewer action, not a RocketSim physics input.');return
        if not entry.get('trigger'):
            QMessageBox.warning(self,'Turbo Test','Select a trigger first.');return
        import uuid
        test_id=uuid.uuid4().hex
        dialog=QDialog(self);dialog.setWindowTitle('Turbo Test — '+self.action_label(action));dialog.resize(570,280)
        root=QVBoxLayout(dialog)
        root.addWidget(QLabel('Offline RocketSim only. Hold the assigned trigger to test; release to stop.'))
        trigger_label={key:label for label,key in self.dashboard_trigger_options()}.get(entry['trigger'],entry['trigger'])
        root.addWidget(QLabel('Trigger: '+trigger_label+' | Delay: '+str(entry.get('delay',DEFAULT_TURBO_DELAY))+' ms'))
        info=QLabel('Waiting for simulator');info.setWordWrap(True);root.addWidget(info)
        report=QLabel();report.setWordWrap(True);root.addWidget(report)
        bar=QHBoxLayout();root.addLayout(bar)
        start=QPushButton('Run Test');bar.addWidget(start)
        stop=QPushButton('Stop');bar.addWidget(stop)
        copy=QPushButton('Copy Results');bar.addWidget(copy)
        close=QPushButton('Close');bar.addWidget(close)
        def begin():
            self.turbo_test=(test_id,action,entry)
            self.turbo_blocked.discard(entry['trigger'])
            self.launch_rocketsim()
            info.setText('Waiting for trigger / simulator')
        def end():
            self.turbo_test=None
            self.turbo_blocked.update(self.physical_active)
            self.publish_turbo(self.physical_active,True)
            info.setText('Stopped')
        def refresh():
            if not self.turbo_test:return
            raw=entry['trigger'] in self.physical_active
            info.setText('Physical trigger: '+('HELD' if raw else 'RELEASED'))
            try:
                data=json.loads((self.mapping_path.parent/'rl-simulation/turbo-status.json').read_text())
                if data.get('test')!=test_id or not 0<=monotonic()-data['stamp']<.5:raise ValueError()
                phase=data.get('phases',{}).get(action,{})
                report.setText('Simulator output: '+('PRESS' if phase.get('pressed') else 'RELEASE')+' | Completed cycles: '+str(phase.get('cycles',0))+' | Actual physics interval (ms): '+str(phase.get('actual_ms','—')))
            except (OSError,ValueError,KeyError):report.setText('Waiting for RocketSim acknowledgement')
        start.clicked.connect(begin);stop.clicked.connect(end)
        copy.clicked.connect(lambda:QApplication.clipboard().setText(dialog.windowTitle()+'\\n'+info.text()+'\\n'+report.text()))
        close.clicked.connect(dialog.reject)
        timer=QTimer(dialog);timer.timeout.connect(refresh);timer.start(50)
        dialog.exec();timer.stop();end()
    def build_macro_row(self,display_row,i,p,cfg):
            entry=cfg.setdefault(str(i),{'enabled':False,'trigger':''})
            check=self.enabled_checkbox(entry['enabled']);self.table.setCellWidget(display_row,0,self.center_enabled_checkbox(check))
            check.toggled.connect(lambda v,e=entry:self.change(e,'enabled',v))
            item=QTableWidgetItem(p['name']);item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            item.setToolTip('\n'.join(dict.fromkeys(self.action_label(step.control) for step in validate(p['steps']) if step.control!='Delay')))
            self.table.setItem(display_row,1,item)
            combo=LimitedComboBox();combo.addItem('-- (Unbind)','')
            for label,key in self.dashboard_trigger_options():combo.addItem(label,key)
            combo.setCurrentIndex(max(0,combo.findData(entry['trigger'])))
            combo.currentIndexChanged.connect(lambda _,e=entry,c=combo:self.change(e,'trigger',c.currentData()))
            self.table.setCellWidget(display_row,2,combo)
            actions=QWidget();row=QHBoxLayout(actions);row.setContentsMargins(4,0,4,0);row.setSpacing(5);row.setAlignment(Qt.AlignmentFlag.AlignCenter)
            b=self.dashboard_icon_button('✎');b.setToolTip('Copy to custom macros' if i>=self.custom_count else 'Edit macro');b.setAccessibleName('Edit '+p['name']);b.clicked.connect(lambda _,i=i:self.edit(i));row.addWidget(b)
            remove=self.dashboard_icon_button('✕');remove.setToolTip('Delete macro')
            remove.setAccessibleName('Delete '+p['name'])
            if i>=self.custom_count:
                remove.setEnabled(False);remove.setToolTip('Preset deletion is not supported')
            remove.setStyleSheet('QPushButton { padding:0px; color:#ff5555; font-weight:bold; } QPushButton:hover { background:#ff5555; color:#282a36; }')
            remove.clicked.connect(lambda _,i=i:self.confirm_delete_macro(i));row.addWidget(remove)
            analyzer=self.dashboard_icon_button();analyzer.setIcon(analyzer_icon());analyzer.setIconSize(QSize(20,20));analyzer.setAccessibleName('Test macro');analyzer.setToolTip('Test macro / Macro Execution Analyzer');analyzer.clicked.connect(lambda _,i=i:self.open_analyzer(i));row.addWidget(analyzer)
            self.table.setCellWidget(display_row,3,actions)
    def open_analyzer(self,i):
        if self.worker and self.worker.is_alive():
            self.status.setText('Stop current playback before analyzing');return
        MacroAnalyzer(self,i).exec()
    def change(self,entry,k,v):
        entry[k]=v;self.save_state()
    def edit(self,i):
        self.cancel()
        try:d=SequenceDialog(self,self.profiles[i])
        except ValueError as e:QMessageBox.warning(self,'Sequence cannot be edited without changing timing',str(e));return
        if d.exec():
            profile={**self.profiles[i],**d.result_profile}
            if i>=self.custom_count:self.add_custom_profile(profile)
            else:
                previous=self.profiles[i]
                self.profiles[i]=profile
                if not self.save_state():
                    self.profiles[i]=previous
                    QMessageBox.warning(self,'Macro not saved','The file changed externally or could not be written. Your disk file was preserved.')
                    self.refresh_macro_files();self.rebuild();return
            self.save_state();self.rebuild()
    def add_custom_profile(self,profile):
        i=self.custom_count
        self.profiles.insert(i,profile)
        self.custom_count+=1
        self.assignments={device:{str(int(k)+(int(k)>=i)):v for k,v in entries.items()} for device,entries in self.assignments.items()}
    def confirm_delete_macro(self,i):
        name=self.profiles[i]['name']
        if QMessageBox.question(self,'Delete macro',f'Delete "{name}" and its trigger assignments?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
            self.delete_macro(i)
    def delete_macro(self,i):
        if i>=self.custom_count:return
        self.cancel()
        old_profiles=self.profiles
        old_assignments=self.assignments
        old_files=list(self.macro_files)
        removed_file=old_files[i] if i<len(old_files) else None
        if removed_file:
            try:
                if json.dumps(self.read_macro_file(self.macros_dir/removed_file),sort_keys=True)!=self.macro_disk.get(removed_file):raise ValueError('File changed externally')
            except (OSError,ValueError,TypeError,KeyError) as e:
                QMessageBox.warning(self,'Delete cancelled',str(e));return
        self.macro_files=old_files[:i]+old_files[i+1:]
        self.profiles=old_profiles[:i]+old_profiles[i+1:]
        self.custom_count-=1
        self.assignments={
            device:{str(int(k)-(int(k)>i)):v for k,v in entries.items() if int(k)!=i}
            for device,entries in old_assignments.items()
        }
        if not self.save_state():
            self.profiles=old_profiles
            self.custom_count+=1
            self.assignments=old_assignments
            self.macro_files=old_files
            QMessageBox.warning(self,'Delete failed','The macro could not be deleted because configuration saving failed.')
        elif removed_file:
            try:
                (self.macros_dir/removed_file).unlink(missing_ok=True)
                self.macro_disk.pop(removed_file,None)
            except OSError as e:QMessageBox.warning(self,'Macro file retained',str(e))
        self.rebuild()
    def custom(self):
        d=SequenceDialog(self,dict(name='Custom macro',steps=[]))
        if d.exec():self.add_custom_profile(d.result_profile);self.save_state();self.rebuild()
    def convert_amc(self):
        from amc_converter import parse,candidates,convert
        from PySide6.QtWidgets import QPlainTextEdit
        p,_=QFileDialog.getOpenFileName(self,'Convert AMC',str(self.macros_dir),'Keyran AMC (*.amc)')
        if not p:return
        try:
            commands,description=parse(p)
            matches=candidates(commands,self.keyboard_mapping)
            dialog=QDialog(self);dialog.setWindowTitle('AMC to JSON Converter');dialog.resize(760,650)
            layout=QVBoxLayout(dialog)
            note=QLabel('Select the logical action for each physical source key. Unique current binding matches are selected automatically. Confirm overrides for files recorded with different bindings.');note.setWordWrap(True);layout.addWidget(note)
            if description:
                desc=QPlainTextEdit(description);desc.setReadOnly(True);desc.setMaximumHeight(155);layout.addWidget(desc)
            table=QTableWidget(len(matches),3);table.setHorizontalHeaderLabels(['Source key','Current binding matches','Logical action'])
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);layout.addWidget(table)
            choices={}
            for i,(key,actions) in enumerate(matches.items()):
                table.setItem(i,0,QTableWidgetItem(key))
                table.setItem(i,1,QTableWidgetItem(', '.join(actions) or 'Unassigned'))
                combo=LimitedComboBox();combo.addItem('Select action…','')
                for action in ACTIONS:combo.addItem(action_label(action,'Keyboard / Mouse',self.action_mapping,self.keyboard_mapping),action)
                if len(actions)==1:combo.setCurrentIndex(combo.findData(actions[0]))
                table.setCellWidget(i,2,combo);choices[key]=combo
            name=QLineEdit(Path(p).stem);form=QFormLayout();form.addRow('Macro name',name);layout.addLayout(form)
            loop=QCheckBox('Convert recognized Horse Dash GoWhile pattern to repeat until stopped (not exact finite-loop semantics)')
            loop.setVisible(any(op=='loop' for _,op,_ in commands));layout.addWidget(loop)
            buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
            export=buttons.addButton('Export JSON',QDialogButtonBox.ButtonRole.ActionRole)
            add=buttons.addButton('Convert & Import',QDialogButtonBox.ButtonRole.ActionRole)
            buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
            def finish(importing):
                try:
                    title=name.text().strip()
                    if not title:raise ValueError('Enter a macro name')
                    profile=convert(commands,{k:c.currentData() for k,c in choices.items()},title,loop.isChecked())
                    validate(profile['steps'])
                    if importing:
                        if not confirm_sequence(self,profile['steps']):return
                        self.add_custom_profile(profile)
                        if not self.save_state():raise ValueError('Could not save imported macro')
                        self.rebuild()
                    else:
                        import uuid
                        directory=self.macros_dir.parent/'converted';directory.mkdir(parents=True,exist_ok=True)
                        slug=''.join(c if c.isalnum() or c in '-_' else '-' for c in title).strip('-')[:80] or 'macro'
                        target=directory/(slug+'-'+uuid.uuid4().hex[:8]+'.json')
                        with target.open('x',encoding='utf-8') as output:json.dump(profile,output,indent=2,ensure_ascii=False)
                        QMessageBox.information(dialog,'AMC converted',str(target))
                    dialog.accept()
                except Exception as e:QMessageBox.warning(dialog,'Conversion failed',str(e))
            export.clicked.connect(lambda:finish(False));add.clicked.connect(lambda:finish(True))
            dialog.exec()
        except Exception as e:QMessageBox.warning(self,'AMC import failed',str(e))
    def import_profile(self):
        p,_=QFileDialog.getOpenFileName(self,'Import macro',str(self.macros_dir),'JSON (*.json)')
        if p:
            try:
                d=json.loads(Path(p).read_text())
                if not confirm_sequence(self,d['steps']):return
                initial_delay=float(d.get('initial_delay',0))
                if not math.isfinite(initial_delay) or not 0<=initial_delay<=60000:raise ValueError('Invalid initial delay')
                self.add_custom_profile(dict(name=d['name'],steps=d['steps'],initial_delay=initial_delay));self.save_state();self.rebuild()
            except Exception as e:QMessageBox.warning(self,'Import failed',str(e))
    def poll(self):
        pygame.event.pump();current={}
        for i in range(pygame.joystick.get_count()):
            try:
                j=pygame.joystick.Joystick(i)
                if 'RL Macro Virtual' in j.get_name():continue
                current[j.get_instance_id()]=j
                if j.get_instance_id() not in self.pads and self.sdl.is_controller(i):self.pads[j.get_instance_id()]=self.sdl.Controller(i)
            except pygame.error:pass
        if set(current)!=set(self.devices):
            selected=self.device.currentData()
            self.devices=current
            self.device.blockSignals(True);self.device.clear()
            self.device.addItem('Keyboard / Mouse','kbm')
            for k,j in current.items():self.device.addItem(j.get_name(),k)
            index=0
            if self.preferred_device!='kbm':
                matches=[k for k,j in current.items() if j.get_guid()==self.preferred_device]
                if matches:index=max(0,self.device.findData(selected if selected in matches else matches[0]))
            self.device.setCurrentIndex(index)
            self.device.blockSignals(False)
            # Hotplug on an unrelated controller must not stop a KBM sequence.
            self.rebuild(cancel_playback=not (self.worker and self.worker.is_alive() and self.playing_kbm))
            self.hid_selection_changed()
        else:self.devices=current
        self.pads={k:v for k,v in self.pads.items() if k in current}
        active=self.global_triggers.poll()
        pads=[self.pads[self.device.currentData()]] if self.device.currentData() in self.pads else list(self.pads.values())
        try:
            for pad in pads:
                keys=('A','B','X','Y','BACK',None,'START','LS','RS','L1','R1','UP','DOWN','LEFT','RIGHT')
                active.update(k for i,k in enumerate(keys) if k and pad.get_button(i))
                for i,k in enumerate(STICK_AXES):
                    axis=pad.get_axis(i)*(-1 if k.endswith('Y') else 1)
                    if axis>16000:active.add(k+'+')
                    elif axis< -16000:active.add(k+'-')
                for i,k in ((4,'L2'),(5,'R2')):
                    if pad.get_axis(i)>16000:active.add(k)
            turbo_active=set(active)
            selected_id=self.device.currentData()
            for pad_id,pad in self.pads.items():
                if pad_id==selected_id:continue
                keys=('A','B','X','Y','BACK',None,'START','LS','RS','L1','R1','UP','DOWN','LEFT','RIGHT')
                turbo_active.update(k for i,k in enumerate(keys) if k and pad.get_button(i))
                for i,k in enumerate(STICK_AXES):
                    axis=pad.get_axis(i)*(-1 if k.endswith('Y') else 1)
                    if axis>16000:turbo_active.add(k+'+')
                    elif axis< -16000:turbo_active.add(k+'-')
                for i,k in ((4,'L2'),(5,'R2')):
                    if pad.get_axis(i)>16000:turbo_active.add(k)
            self.physical_active=frozenset(turbo_active)
            rising=active-self.previous;self.previous=active
            turbo_rising=turbo_active-self.previous_turbo;self.previous_turbo=turbo_active
            self.publish_turbo(turbo_active if QApplication.activeModalWidget() is None or self.turbo_test else set())
            if QApplication.activeModalWidget() is not None:return
            if self.worker and self.worker.is_alive():
                if not self.playing_analysis and self.playing_trigger:
                    trigger_active=turbo_active if self.playing_turbo else active
                    trigger_rising=turbo_rising if self.playing_turbo else rising
                    if self.playing_mode=='toggle' and self.playing_trigger in trigger_rising:
                        self.cancel('toggle trigger pressed again')
                    elif self.playing_mode=='held' and self.playing_trigger not in trigger_active:
                        self.cancel('held trigger released')
                return
            for i,entry in self.assignments.get(self.device_key(),{}).items():
                if entry['enabled'] and entry['trigger'] in rising and 0<=int(i)<len(self.profiles) and self.preset_visible(int(i)):
                    self.play(int(i));break
            else:
                for action,entry in self.turbo_config().items():
                    if action in ACTIONS and entry.get('enabled') and entry.get('trigger') in turbo_rising:
                        self.play_turbo(action,entry);break
        except pygame.error as e:
            self.physical_active=frozenset(self.global_triggers.poll())
            if self.worker and self.worker.is_alive() and not self.playing_kbm:
                self.cancel('controller polling error: '+str(e))
    def selected_hid_path(self):
        if not sys.platform.startswith('linux'):return None
        from hid_bpf_output import find_device
        j=self.devices.get(self.device.currentData())
        if j is None:return None
        guid=j.get_guid()
        vendor=int.from_bytes(bytes.fromhex(guid[8:12]),'little')
        product=int.from_bytes(bytes.fromhex(guid[16:20]),'little')
        return find_device(j.get_name(),vendor,product)
    def hid_selection_changed(self,*args):
        self.session_attempted=None
        QTimer.singleShot(0,self.prepare_hid_session)
    def prepare_hid_session(self):
        if self.worker and self.worker.is_alive():
            self.hid_prepare_pending=True;return
        self.hid_prepare_pending=False
        try:path=self.selected_hid_path()
        except Exception as e:self.status.setText(str(e));return
        if path is None:return
        if self.hid_session and self.hid_session.alive() and self.hid_path==path:return
        if self.session_attempted==path:return
        self.session_attempted=path
        self.playing_trigger=None
        self.stop.clear()
        self.status.setText('Initializing HID-BPF — first use or helper update may require authorization')
        self.worker=threading.Thread(target=self.open_hid_session,args=(path,),daemon=True)
        self.worker.start()
    def open_hid_session(self,path):
        try:
            self.connect_hid_session(path)
            if self.stop.is_set():
                self.hid_session.close();self.hid_session=None;self.hid_path=None
                self.finished.emit('HID-BPF initialization canceled')
            else:self.finished.emit('HID-BPF ready — all controller macros share this session')
        except Exception as e:self.finished.emit('HID-BPF initialization failed: '+str(e))
    def connect_hid_session(self,path):
        if self.hid_session:
            self.hid_session.close()
            self.hid_session=None;self.hid_path=None
        from hid_bpf_output import PhysicalOutput
        self.hid_session=PhysicalOutput(path);self.hid_path=path
    def session_output(self,path):
        if not self.hid_session or not self.hid_session.alive() or self.hid_path!=path:
            if self.session_attempted==path and self.hid_session is None:
                raise RuntimeError('HID-BPF session unavailable. Reselect the USB controller to retry authorization.')
            self.session_attempted=path
            self.connect_hid_session(path)
        self.hid_session.clear()
        return self.hid_session
    def release_output(self,output):
        if output is self.hid_session:
            try:output.clear()
            except Exception:
                try:output.close()
                finally:self.hid_session=None;self.hid_path=None;self.session_attempted=None
                raise
        elif output is self.kbm_session:output.clear()
        else:output.close()
    def show_test_progress(self,message):
        self.status.setText(message)
    def test_cross(self):
        if self.worker and self.worker.is_alive():
            self.status.setText('Stop current playback before starting the test')
            return
        try:
            if not sys.platform.startswith('linux'):raise RuntimeError('Physical controller test requires Linux')
            from hid_bpf_output import find_device
            j=self.devices.get(self.device.currentData())
            if j is None:raise RuntimeError('Select the connected physical controller first')
            guid=j.get_guid()
            vendor=int.from_bytes(bytes.fromhex(guid[8:12]),'little')
            product=int.from_bytes(bytes.fromhex(guid[16:20]),'little')
            path=find_device(j.get_name(),vendor,product)
        except Exception as e:
            self.status.setText('Test error: '+str(e));return
        self.playing_index=None
        self.playing_trigger=None
        self.stop.clear()
        self.status.setText('Testing Cross / A on '+path+' — Stop to cancel')
        self.worker=threading.Thread(target=self.run_cross_test,args=(path,),daemon=True)
        self.worker.start()
    def run_cross_test(self,path):
        output=None
        message='Cross test stopped'
        count=0
        try:
            output=self.session_output(path)
            deadline=monotonic()
            while not self.stop.is_set():
                output.set('A',1)
                count+=1
                self.test_progress.emit(f'Test {path}: Cross / A press #{count} — Stop to cancel')
                self.stop.wait(.1)
                output.set('A',0)
                deadline+=1
                if self.stop.wait(max(0,deadline-monotonic())):break
        except Exception as e:message='Test error: '+str(e)
        finally:
            if output:
                try:self.release_output(output)
                except Exception as e:message+=' | cleanup: '+str(e)
            self.finished.emit(message+f' ({count} press writes)')
    def play(self,i,analysis=None):
        if not self.preset_visible(i):return
        if self.worker and self.worker.is_alive():return
        kbm=self.kind()=='Keyboard / Mouse'
        path=None
        try:
            if not kbm and sys.platform.startswith('linux'):
                from hid_bpf_output import find_device
                j=self.devices.get(self.device.currentData())
                if j is None:raise RuntimeError('No physical controller selected')
                guid=j.get_guid()
                vendor=int.from_bytes(bytes.fromhex(guid[8:12]),'little')
                product=int.from_bytes(bytes.fromhex(guid[16:20]),'little')
                path=find_device(j.get_name(),vendor,product)
            elif not kbm:raise RuntimeError('Direct physical controller output is currently Linux only')
            resolved=[]
            source_steps=validate(self.profiles[i]['steps'])
            for s in source_steps:
                if s.control=='Delay':resolved.append(s);continue
                source=ACTIONS.get(s.control,s.control)
                if kbm:
                    target=self.keyboard_mapping.get(s.control,'')
                    if not target.startswith(('key:','mouse:')):raise ValueError('Assign '+s.control+' in Rocket League Bindings')
                    resolved.append(Step(target,int(s.value!=0),s.delay,explicit_delay=s.explicit_delay))
                else:
                    target=signed_binding(s.control,self.action_mapping.get(s.control,s.control))
                    resolved.append(resolve_step(s,target,source))
            steps=resolved
            initial_delay=float(self.profiles[i].get('initial_delay',0))
            if not math.isfinite(initial_delay) or not 0<=initial_delay<=60000:raise ValueError('Invalid initial delay')
            if not steps:return
            mode=activation_mode(self.profiles[i])
            repeat_from,repeat_to=repeat_bounds(self.profiles[i]) if analysis is None else (None,None)
        except Exception as e:self.status.setText(str(e));return
        self.playing_kbm=kbm;self.playing_analysis=analysis is not None;self.playing_turbo=False;self.cancel_reason=None
        self.playing_mode=mode
        self.playing_trigger=None if self.playing_analysis else self.assignments.get(self.device_key(),{}).get(str(i),{}).get('trigger')
        self.playing_index=i;self.stop.clear();self.worker=threading.Thread(target=self.run,args=(steps,repeat_from,kbm,path,initial_delay,self.profiles[i]['name'],source_steps,analysis,self.zero_delay_ms if self.zero_delay_enabled else 0.0,repeat_to),daemon=True);self.status.setText('Playing '+self.profiles[i]['name']+(' via '+path if path else ''));self.worker.start()
    def run(self,steps,repeat_from=None,kbm=False,path=None,initial_delay=0,profile_name='Unknown',source_steps=None,analysis=None,zero_delay_ms=0.0,repeat_to=None):
        output=None
        message='Finished'
        trace=[];started=monotonic();held={};completed=0;completed_instructions=0;pass_number=0
        trace_path=self.macros_dir.parent/'playback.log'
        def record(event,**fields):
            trace.append(dict(elapsed_ms=round((monotonic()-started)*1000,3),event=event,**fields))
        record('start',macro=profile_name,mode='KBM' if kbm else 'controller',instructions=len(steps),programmed_ms=initial_delay+sum(s.delay for s in steps),zero_delay_ms=zero_delay_ms,effective_ms=initial_delay+sum(effective_delay(s.delay,s.explicit_delay,zero_delay_ms) for s in steps),repeat_from=repeat_from,repeat_to=repeat_to,bindings=[dict(row=i+1,source=s.control,target=t.control,action=s.action,value=t.value,delay_ms=s.delay) for i,(s,t) in enumerate(zip(source_steps or steps,steps))])
        try:
            if kbm:
                if self.kbm_session is None:raise RuntimeError('Keyboard/mouse output unavailable: '+(self.kbm_error or 'initializing'))
                output=self.kbm_session
            else:
                output=self.session_output(path)
            if analysis is not None:analysis['capture']=InputCapture(output,kbm)
            record('output_ready')
            if initial_delay:
                before=monotonic();interrupted=self.stop.wait(initial_delay/1000)
                record('initial_wait',requested_ms=initial_delay,actual_ms=round((monotonic()-before)*1000,3),interrupted=interrupted)
                if interrupted:message='Stopped';return
            segment=steps if repeat_from is None or repeat_to is None else steps[:repeat_to+1]
            active_directions={}
            suppressed=set()
            preserve=kbm and self.preserve_held_inputs and not getattr(self,'playing_turbo',False)
            controller_bindings=dict(self.action_mapping)
            keyboard_bindings=dict(self.keyboard_mapping)
            # Match every logical action sharing the same keyboard output.
            physical_by_output={}
            if preserve:
                for logical,key in keyboard_bindings.items():
                    if not key:continue
                    button=signed_binding(logical,controller_bindings.get(logical,''))
                    if button:physical_by_output.setdefault(key,set()).add(button)
            # Each script command is independent; delay is a wait after submission.
            if analysis is not None:analysis['origin']=monotonic()
            while not self.stop.is_set():
                pass_number+=1
                row_offset=0 if pass_number==1 else repeat_from
                for frame_index,(changes,delay) in enumerate(frames(segment,individual=True)):
                    if self.stop.is_set():break
                    rows=[row_offset+frame_index+1]
                    input_rows=[row for row in rows if steps[row-1].control!='Delay']
                    if preserve and changes:
                        filtered=[]
                        for control,value,action,direction in changes:
                            physical=self.physical_active
                            blocked=control in physical or bool(physical_by_output.get(control,set()) & physical)
                            skip=False
                            if value:
                                if control in suppressed:skip=True
                                elif blocked and control not in held:
                                    suppressed.add(control);skip=True
                            elif control in suppressed:
                                suppressed.discard(control);skip=True
                            elif blocked and control not in held:
                                skip=True
                            if skip:
                                record('output_preserved',row=rows[0],pass_number=pass_number,control=control,value=value)
                                if analysis is not None:analysis.setdefault('suppressed',{})[rows[0]]=control
                            else:filtered.append((control,value,action,direction))
                        changes=filtered
                    for control,value,action,direction in changes:
                        if action=='release' and not kbm:
                            if direction and active_directions.get(control)!=direction:continue
                            output.release(control,flush=False)
                            active_directions.pop(control,None)
                        else:
                            output.set(control,value,flush=False)
                            if direction and value:active_directions[control]=direction
                            elif control in STICK_AXES:
                                if value:active_directions[control]=control+('+' if value>0 else '-')
                                else:active_directions.pop(control,None)
                    if changes:
                        output.flush()
                        sent=monotonic()
                        if analysis is not None:
                            for row,(control,value,action,direction) in zip(input_rows,changes):
                                analysis['submitted'].append((row,control,value,(sent-analysis['origin'])*1000))
                        for change_index,(control,value,action,direction) in enumerate(changes):
                            if kbm:
                                fields=dict(row=input_rows[change_index],pass_number=pass_number,control=control,value=value,action='press' if value else 'release')
                                if value:held.setdefault(control,sent)
                                elif control in held:fields['held_ms']=round((sent-held.pop(control))*1000,3)
                                record('output_submitted',**fields)
                            else:record('controller_report',pass_number=pass_number,control=control,value=value,action=action)
                    # Standalone waits do not emit a controller report.
                    hold=effective_delay(delay,segment[frame_index].explicit_delay,zero_delay_ms)
                    interrupted=self.stop.is_set()
                    if hold>0 or segment[frame_index].explicit_delay:
                        before=monotonic()
                        remaining=hold/1000
                        interrupted=self.stop.wait(remaining) if remaining>0 else self.stop.is_set()
                        record('wait',row=rows[-1] if kbm else None,pass_number=pass_number,requested_ms=delay,scheduled_ms=hold,actual_ms=round((monotonic()-before)*1000,3),interrupted=interrupted)
                    if interrupted:break
                    completed+=1
                    completed_instructions+=len(rows)
                if repeat_from is None:break
                segment=steps[repeat_from:None if repeat_to is None else repeat_to+1]
                if not segment:break
                if not any(effective_delay(s.delay,s.explicit_delay,zero_delay_ms) for s in segment):
                    # Yield without inserting a programmed delay into the sequence.
                    if self.stop.wait(.001):break
            if self.stop.is_set():message='Stopped'
        except Exception as e:message='Output error: '+str(e)
        finally:
            if analysis is not None and analysis.get('capture') is not None:
                analysis['capture'].finish()
            if output:
                try:self.release_output(output)
                except Exception as e:message+=' | cleanup: '+str(e)
            if self.stop.is_set():record('cancel',reason=self.cancel_reason or 'unspecified stop event')
            record('end',result=message,completed_instructions=completed_instructions if kbm else None,completed_frames=completed,expected_instructions=len(steps),passes=pass_number,held_before_cleanup=list(held))
            try:
                trace_path.parent.mkdir(parents=True,exist_ok=True)
                with trace_path.open('w',encoding='utf-8') as log:
                    for entry in trace:log.write(json.dumps(entry,ensure_ascii=False)+'\n')
                message+=' | Trace: '+str(trace_path)
            except OSError as e:message+=' | Trace write failed: '+str(e)
            if analysis is not None:analysis.update(done=True,result=message)
            self.finished.emit(message)
    def done(self,message):
        self.playing_turbo=False;self.status.setText(message)
        if self.hid_prepare_pending:QTimer.singleShot(100,self.prepare_hid_session)
    def cancel(self,reason='Stop button or explicit cancellation'):
        if not self.stop.is_set():
            self.cancel_reason=reason if isinstance(reason,str) else 'Stop button'
        self.stop.set()
        self.turbo_blocked.update(self.physical_active)
        self.publish_turbo(set(),True)
    def closeEvent(self,event):
        self.cancel('application closing')
        if not self.save_state():
            if QMessageBox.question(self,'Configuration save failed','Could not save your bindings and macros. Exit without saving?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.Yes)!=QMessageBox.StandardButton.Yes:
                event.ignore();return
        if self.worker:
            self.worker.join(timeout=3)
            if self.worker.is_alive():
                self.status.setText('Waiting for HID-BPF operation to finish; close again after it completes')
                event.ignore();return
        if self.hid_session:
            try:self.hid_session.close()
            except Exception as e:self.status.setText('HID-BPF cleanup: '+str(e));event.ignore();return
            self.hid_session=None;self.hid_path=None
        if self.kbm_session:
            try:self.kbm_session.close()
            except Exception as e:self.status.setText('Keyboard/mouse cleanup: '+str(e));event.ignore();return
            self.kbm_session=None
        self.timer.stop()
        self.global_triggers.close()
        pygame.quit()
        event.accept()

class WheelGuard(QObject):
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Wheel and isinstance(obj,(QComboBox,QAbstractSpinBox)):
            if isinstance(obj,QComboBox) and obj.view().isVisible():
                return False
            # Scroll the containing table rather than editing a value.
            parent=obj.parentWidget()
            while parent is not None:
                if isinstance(parent,QAbstractItemView):
                    bar=parent.verticalScrollBar()
                    delta=event.pixelDelta().y()
                    if delta:bar.setValue(bar.value()-delta)
                    else:bar.setValue(bar.value()-int(event.angleDelta().y()/120)*3*bar.singleStep())
                    break
                parent=parent.parentWidget()
            return True
        return super().eventFilter(obj,event)

def main():
    app=QApplication(sys.argv)
    from PySide6.QtGui import QIcon
    app.setWindowIcon(QIcon(str(Path(__file__).resolve().parent/'assets'/'rl-macro-icon.svg')))
    wheel_guard=WheelGuard(app);app.installEventFilter(wheel_guard)
    app.setStyle('Fusion')
    app.setStyleSheet('QWidget { background:#282a36; color:#f8f8f2; font-size:14px; } QPushButton, QComboBox, QLineEdit, QSpinBox { background:#44475a; padding:6px; border:1px solid #6272a4; border-radius:4px; } QPushButton:hover { background:#6272a4; } QHeaderView::section { background:#44475a; padding:6px; } QTableWidget { alternate-background-color:#343746; gridline-color:#44475a; selection-background-color:#6272a4; }')
    w=Window(); w.show()
    sys.exit(app.exec())

if __name__=='__main__':main()