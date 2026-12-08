"""Render the real mapping dialog offscreen; no hardware or input injection needed."""
import os
import sys
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pygame
from PySide6.QtWidgets import QApplication
from mapping import MappingDialog, FAMILIES
from rl_macro import Window

def main():
    app = QApplication([])
    app.setStyle('Fusion')
    pygame.init()
    output = Path('screenshots')
    output.mkdir(exist_ok=True)
    dialog = MappingDialog(None, None, {})
    dialog.resize(1120, 650)
    dialog.show()
    for family in FAMILIES[1:]:
        dialog.kind.setCurrentText(family)
        app.processEvents()
        assert dialog.blueprint.hits, family
        if family in ('DualSense','Xbox','8BitDo','Keyboard / Mouse'):
            assert not dialog.blueprint.art.isNull(), 'Artwork failed to decode'
            assert dialog.blueprint.art_rect is not None, 'Artwork not displayed'
        image = dialog.grab()
        path = output / (family.lower().replace(' / ', '-').replace(' ', '-') + '.png')
        assert image.save(str(path)), path
        print(path, image.width(), image.height())
    dialog.close()
    pygame.quit()

if __name__ == '__main__':
    main()
