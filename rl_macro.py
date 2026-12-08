import sys
import json
import threading
from pathlib import Path
from dataclasses import dataclass
from time import monotonic
import pygame
from mapping import MappingDialog
from action_bindings import ActionBindings, ACTIONS, KEYBOARD
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QComboBox, QTableWidget, QTableWidgetItem,
    QSpinBox, QCheckBox, QLineEdit, QFileDialog, QMessageBox, QHeaderView)

BUTTONS = ('A','B','X','Y','L1','R1','BACK','START','LS','RS','UP','DOWN','LEFT','RIGHT')
AXES = ('LX','LY','RX','RY','L2','R2')
LEGACY_CONTROLS = {'LB':'L1','RB':'R1','LT':'L2','RT':'R2'}
def canonical(control):
    return LEGACY_CONTROLS.get(control,control)

@dataclass(frozen=True)
class Step:
    control: str
    value: int
    delay: int

def validate(rows):
    result = []
    for row in rows:
        c, v, d = canonical(row['control']), int(row['value']), int(row['delay'])
        if c not in BUTTONS + AXES + tuple(ACTIONS) or not 0 <= d <= 60000:
            raise ValueError('Invalid control or delay')
        base=ACTIONS.get(c,c)
        lo, hi = (0,1) if base in BUTTONS else (0,255) if base in ('L2','R2') else (-32767,32767)
        if not lo <= v <= hi:
            raise ValueError(f'{c} value must be {lo} to {hi}')
        result.append(Step(c,v,d))
    return result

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

    def set(self,c,v):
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
            self.pad.update()
        else:
            self.pad.write(self.e.EV_KEY if c in BUTTONS else self.e.EV_ABS,
                           (self.buttons if c in BUTTONS else self.axes)[c],-v if c in ('LY','RY') else v)
            self.pad.syn()

    def close(self):
        if sys.platform=='win32':
            self.pad.reset()
            self.pad.update()
        else:
            try:
                for c in self.values: self.set(c,0)
            finally: self.pad.close()

class Window(QWidget):
    finished=Signal(str)
    def __init__(self):
        super().__init__()
        self.setWindowTitle('RL Macro')
        self.resize(900,600)
        pygame.init()
        pygame.joystick.init()
        self.devices={}
        self.physical_mapping={}
        self.action_mapping=dict(ACTIONS)
        self.keyboard_mapping=dict(KEYBOARD)
        self.mapping_path=Path.home()/'.rl-macro-bindings.json'
        try:
            data=json.loads(self.mapping_path.read_text(encoding='utf-8'))
            self.physical_mapping={guid:{canonical(k):v for k,v in bindings.items()} for guid,bindings in data.get('physical',{}).items()}
            self.action_mapping.update({k:canonical(v) for k,v in data.get('controller',{}).items()})
            self.keyboard_mapping.update(data.get('keyboard',{}))
        except (OSError,ValueError,TypeError): pass
        self.previous=False
        self.stop=threading.Event()
        self.worker=None
        self.finished.connect(self.done)
        root=QVBoxLayout(self)
        root.addWidget(QLabel('RL MACRO  |  Controller sequence editor'))
        self.device=QComboBox()
        root.addWidget(self.device)
        mapping_bar=QHBoxLayout()
        for label,fn in [('Controller mapping',self.map_controller),('Rocket League bindings',self.map_actions)]:
            b=QPushButton(label);b.clicked.connect(fn);mapping_bar.addWidget(b)
        root.addLayout(mapping_bar)
        self.live=QLabel('No controller')
        root.addWidget(self.live)
        bar=QHBoxLayout()
        self.name=QLineEdit('Untitled')
        self.enabled=QCheckBox('Enable controller trigger')
        self.first=QSpinBox(); self.first.setRange(0,255)
        self.second=QSpinBox(); self.second.setRange(-1,255); self.second.setValue(-1); self.second.setSpecialValueText('None')
        self.repeat=QCheckBox('Repeat')
        for w in (self.name,self.enabled,QLabel('Button'),self.first,QLabel('Second'),self.second,self.repeat): bar.addWidget(w)
        root.addLayout(bar)
        self.table=QTableWidget(0,3)
        self.table.setHorizontalHeaderLabels(['Control','Value (0=release, 1=press)','Delay after action (ms)'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        root.addWidget(self.table)
        buttons=QHBoxLayout()
        for label,fn in [('Add action',self.add),('Insert',self.insert),('Delete',self.delete),('Open profile',self.load),('Save profile',self.save),('Play',self.play),('Stop',self.cancel)]:
            b=QPushButton(label); b.clicked.connect(fn); buttons.addWidget(b)
        root.addLayout(buttons)
        self.status=QLabel('Ready — test only where macros are permitted')
        root.addWidget(self.status)
        self.timer=QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(10)
        self.poll()
    def save_mappings(self):
        try:
            tmp=self.mapping_path.with_suffix('.tmp')
            tmp.write_text(json.dumps({'physical':self.physical_mapping,'controller':self.action_mapping,'keyboard':self.keyboard_mapping},indent=2),encoding='utf-8')
            tmp.replace(self.mapping_path)
        except OSError as e: QMessageBox.warning(self,'Mapping save failed',str(e))
    def map_controller(self):
        self.cancel()
        self.enabled.setChecked(False)
        j=self.devices.get(self.device.currentData())
        key=j.get_guid() if j else 'keyboard'
        dialog=MappingDialog(self,j,self.physical_mapping.get(key,{}))
        if dialog.exec():
            self.physical_mapping[key]=dialog.mapping
            self.save_mappings()
    def map_actions(self):
        self.cancel()
        self.enabled.setChecked(False)
        dialog=ActionBindings(self,self.action_mapping,self.keyboard_mapping)
        if dialog.exec():
            self.action_mapping,self.keyboard_mapping=dialog.bindings()
            self.save_mappings()
    def add(self): self.add_row(self.table.rowCount())
    def insert(self): self.add_row(max(0,self.table.currentRow()))
    def delete(self):
        if self.table.currentRow()>=0: self.table.removeRow(self.table.currentRow())
    def add_row(self,i,c='A',v=1,d=50):
        self.table.insertRow(i)
        combo=QComboBox(); combo.addItems(BUTTONS+AXES+tuple(ACTIONS)); combo.setCurrentText(canonical(c))
        self.table.setCellWidget(i,0,combo)
        for j,n in ((1,v),(2,d)): self.table.setItem(i,j,QTableWidgetItem(str(n)))
    def rows(self):
        return [dict(control=self.table.cellWidget(i,0).currentText(),value=int(self.table.item(i,1).text()),delay=int(self.table.item(i,2).text())) for i in range(self.table.rowCount())]
    def save(self):
        try:
            rows=self.rows(); validate(rows)
            p,_=QFileDialog.getSaveFileName(self,'Save profile','','JSON (*.json)')
            if p:
                Path(p).write_text(json.dumps(dict(version=1,name=self.name.text(),first=self.first.value(),second=self.second.value(),repeat=self.repeat.isChecked(),steps=rows),indent=2),encoding='utf-8')
        except Exception as e: QMessageBox.warning(self,'Profile error',str(e))
    def load(self):
        p,_=QFileDialog.getOpenFileName(self,'Open profile','','JSON (*.json)')
        if not p:return
        try:
            data=json.loads(Path(p).read_text(encoding='utf-8'))
            if data.get('version')!=1: raise ValueError('Unsupported profile version')
            steps=validate(data['steps'])
            first,second=int(data['first']),int(data['second'])
            if not 0<=first<=255 or not -1<=second<=255: raise ValueError('Invalid trigger')
            self.cancel(); self.enabled.setChecked(False)
            self.name.setText(str(data['name'])); self.first.setValue(first); self.second.setValue(second); self.repeat.setChecked(bool(data['repeat']))
            self.table.setRowCount(0)
            for s in steps:self.add_row(self.table.rowCount(),s.control,s.value,s.delay)
        except Exception as e: QMessageBox.warning(self,'Profile error',str(e))
    def poll(self):
        pygame.event.pump()
        current={}
        for i in range(pygame.joystick.get_count()):
            try:
                j=pygame.joystick.Joystick(i)
                if 'RL Macro Virtual' not in j.get_name():
                    current[j.get_instance_id()]=j
            except pygame.error: pass
        if set(current)!=set(self.devices):
            selected=self.device.currentData()
            self.device.clear()
            for k,j in current.items():self.device.addItem(j.get_name(),k)
            index=self.device.findData(selected)
            if index>=0:self.device.setCurrentIndex(index)
            self.previous=False
        self.devices=current
        j=current.get(self.device.currentData())
        if j is None:
            self.live.setText('No controller'); self.previous=False
            if self.enabled.isChecked():self.cancel()
            return
        try:
            pressed=[i for i in range(j.get_numbuttons()) if j.get_button(i)]
            self.live.setText('Buttons: '+', '.join(map(str,pressed))+' | Axes: '+', '.join(f'{j.get_axis(i):+.2f}' for i in range(j.get_numaxes())))
            active=self.first.value() in pressed and (self.second.value()==-1 or self.second.value() in pressed)
            if active and not self.previous and self.enabled.isChecked(): self.play()
            self.previous=active
        except pygame.error:self.cancel()
    def play(self):
        if self.worker and self.worker.is_alive():return
        try:
            steps=validate(self.rows())
            resolved=[]
            for s in steps:
                target=self.action_mapping.get(s.control,s.control)
                source=ACTIONS.get(s.control,s.control)
                value=s.value
                if source in BUTTONS and target in AXES:
                    value=value*(255 if target in ('L2','R2') else 32767)
                elif source in AXES and target in BUTTONS:
                    value=int(value!=0)
                elif source in ('L2','R2') and target not in ('L2','R2'):
                    value=round(value*32767/255)
                elif source in AXES and source not in ('L2','R2') and target in ('L2','R2'):
                    value=round(abs(value)*255/32767)
                resolved.append(dict(control=target,value=value,delay=s.delay))
            steps=validate(resolved)
            if not steps:raise ValueError('Add at least one action')
            repeat=self.repeat.isChecked()
            if repeat and not any(s.delay for s in steps):raise ValueError('Repeating sequences need a nonzero delay')
        except Exception as e: self.status.setText(str(e));return
        self.stop.clear()
        self.worker=threading.Thread(target=self.run,args=(steps,repeat),daemon=True)
        self.status.setText('Playing')
        self.worker.start()
    def run(self,steps,repeat):
        output=None
        message='Finished'
        try:
            output=Output()
            deadline=monotonic()
            while not self.stop.is_set():
                for s in steps:
                    if self.stop.is_set():break
                    output.set(s.control,s.value)
                    deadline+=s.delay/1000
                    if self.stop.wait(max(0,deadline-monotonic())):break
                if not repeat:break
            if self.stop.is_set():message='Stopped'
        except Exception as e:message='Output error: '+str(e)
        finally:
            if output:
                try:output.close()
                except Exception as e:message+=' | cleanup: '+str(e)
            self.finished.emit(message)
    def done(self,message):self.status.setText(message)
    def cancel(self):self.stop.set()
    def closeEvent(self,event):
        self.cancel()
        if self.worker:self.worker.join(timeout=2)
        pygame.quit()
        event.accept()

def main():
    app=QApplication(sys.argv)
    app.setStyle('Fusion')
    app.setStyleSheet('QWidget { background:#282a36; color:#f8f8f2; font-size:14px; } QPushButton, QComboBox, QLineEdit, QSpinBox { background:#44475a; padding:6px; border:1px solid #6272a4; border-radius:4px; } QPushButton:hover { background:#6272a4; } QHeaderView::section { background:#44475a; padding:6px; } QTableWidget { alternate-background-color:#343746; gridline-color:#44475a; selection-background-color:#6272a4; }')
    w=Window(); w.show()
    sys.exit(app.exec())

if __name__=='__main__':main()
