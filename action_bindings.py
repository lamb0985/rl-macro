"""Rocket League semantic bindings, independent of physical trigger bindings."""
ACTIONS = {
    'Jump':'A', 'Boost':'B', 'Powerslide':'X', 'Air Roll':'X',
    'Air Roll Left':'L1', 'Air Roll Right':'R1', 'Ball Camera':'Y',
    'Accelerate':'R2', 'Brake / Reverse':'L2',
    'Steer Left':'LX', 'Steer Right':'LX', 'Pitch Up':'LY', 'Pitch Down':'LY',
    'Yaw Left':'LX', 'Yaw Right':'LX'
}
KEYBOARD = {
    'Jump':'mouse:right', 'Boost':'mouse:left', 'Powerslide':'key:shift',
    'Air Roll':'key:shift', 'Air Roll Left':'key:q', 'Air Roll Right':'key:e',
    'Ball Camera':'key:space', 'Accelerate':'key:w', 'Brake / Reverse':'key:s',
    'Steer Left':'key:a', 'Steer Right':'key:d', 'Pitch Up':'key:s',
    'Pitch Down':'key:w', 'Yaw Left':'key:a', 'Yaw Right':'key:d'
}
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QTableWidget,QTableWidgetItem,QComboBox,QDialogButtonBox,QHeaderView
from mapping import CONTROLS
from dropdown import LimitedComboBox

class ActionBindings(QDialog):
    def __init__(self,parent,controller,keyboard):
        super().__init__(parent)
        self.setWindowTitle('Rocket League action bindings')
        self.resize(750,650)
        root=QVBoxLayout(self)
        root.addWidget(QLabel('Match these assignments to Rocket League Settings > Controls > View/Change Bindings.'))
        self.table=QTableWidget(len(ACTIONS),3)
        self.table.setHorizontalHeaderLabels(['Rocket League action','Controller output','Keyboard / mouse'])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        root.addWidget(self.table)
        for i,action in enumerate(ACTIONS):
            from PySide6.QtCore import Qt
            item=QTableWidgetItem(action);item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(i,0,item)
            combo=LimitedComboBox();combo.addItems(CONTROLS);combo.setCurrentText(controller.get(action,ACTIONS[action]))
            self.table.setCellWidget(i,1,combo)
            self.table.setItem(i,2,QTableWidgetItem(keyboard.get(action,KEYBOARD[action])))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);root.addWidget(buttons)
    def bindings(self):
        return ({a:self.table.cellWidget(i,1).currentText() for i,a in enumerate(ACTIONS)},
                {a:self.table.item(i,2).text() for i,a in enumerate(ACTIONS)})
