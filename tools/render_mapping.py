"""Render the current Rocket League bindings dialog with representative shared bindings."""
import os
import sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ.setdefault('SDL_VIDEODRIVER','dummy')
os.environ.setdefault('SDL_AUDIODRIVER','dummy')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from mapping import FAMILIES
from rl_macro import GameBindings, SequenceDialog, trigger_options, control_options
from action_bindings import ACTIONS, KEYBOARD

def main():
    app=QApplication([])
    app.setStyle('Fusion')
    app.setStyleSheet('QWidget { background:#282a36; color:#f8f8f2; font-size:14px; } QPushButton, QComboBox, QLineEdit, QSpinBox { background:#44475a; padding:6px; border:1px solid #6272a4; border-radius:4px; } QHeaderView::section { background:#44475a; padding:6px; }')
    assert {'key:up','key:down','key:left','key:right'} <= {key for _,key in trigger_options('Keyboard / Mouse')}
    expected={'L1':'L1','R1':'R1','L2':'L2','R2':'R2','LS':'L3','RS':'R3','UP':'D-pad Up','DOWN':'D-pad Down','LEFT':'D-pad Left','RIGHT':'D-pad Right'}
    for family in ('DualSense','DualShock 4','Xbox','8BitDo','Generic'):
        for options in (trigger_options(family),control_options(family)):
            labels={key:label for label,key in options}
            assert all(labels.get(k)==v for k,v in expected.items()), (family,labels)
    sequence=SequenceDialog(None,{'name':'Input regression','steps':[{'control':k,'value':1,'delay':10} for k in expected]})
    for i,(k,v) in enumerate(expected.items()):
        combo=sequence.table.cellWidget(i,0)
        assert combo.currentData()==k and combo.currentText()==v,(k,combo.currentText())
    sequence.close()
    output=Path('screenshots')
    output.mkdir(exist_ok=True)
    for family in FAMILIES[1:]:
        dialog=GameBindings(None,family,ACTIONS,KEYBOARD)
        dialog.show()
        app.processEvents()
        assert dialog.art.hits,family
        assert not dialog.art.art.isNull(),family
        assert dialog.art.art_rect is not None,family
        dialog.table.setCurrentCell(0,0)
        app.processEvents()
        assert 'Jump' in dialog.detail.text(),family
        path=output/(family.lower().replace(' / ','-').replace(' ','-')+'.png')
        assert dialog.grab().save(str(path)),path
        print(path)
        dialog.close()
if __name__=='__main__':main()
