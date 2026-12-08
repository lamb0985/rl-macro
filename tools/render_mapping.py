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
from rl_macro import GameBindings, trigger_options
from action_bindings import ACTIONS, KEYBOARD

def main():
    app=QApplication([])
    app.setStyle('Fusion')
    app.setStyleSheet('QWidget { background:#282a36; color:#f8f8f2; font-size:14px; } QPushButton, QComboBox, QLineEdit, QSpinBox { background:#44475a; padding:6px; border:1px solid #6272a4; border-radius:4px; } QHeaderView::section { background:#44475a; padding:6px; }')
    assert {'key:up','key:down','key:left','key:right'} <= {key for _,key in trigger_options('Keyboard / Mouse')}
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
