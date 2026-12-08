"""Global keyboard/mouse trigger polling without grabbing input devices."""
import sys
from time import monotonic

KEYS=list('abcdefghijklmnopqrstuvwxyz0123456789')+['space','shift','ctrl','alt','tab','enter','escape','up','down','left','right']+[f'f{i}' for i in range(1,13)]
MOUSE=['left','right','middle']

class GlobalTriggers:
    def __init__(self):
        self.devices={}
        self.next_scan=0
        self.warned=False
        if sys.platform.startswith('linux'):
            from evdev import ecodes as e
            self.codes={}
            for key in KEYS:
                names={'shift':['LEFTSHIFT','RIGHTSHIFT'],'ctrl':['LEFTCTRL','RIGHTCTRL'],'alt':['LEFTALT','RIGHTALT'],'escape':['ESC']}.get(key,[key.upper()])
                for name in names:
                    code=getattr(e,'KEY_'+name,None)
                    if code is not None:self.codes[code]='key:'+key
                    else:print('Unavailable trigger key: KEY_'+name,file=sys.stderr)
            for key in MOUSE:self.codes[getattr(e,'BTN_'+key.upper())]='mouse:'+key
        elif sys.platform=='win32':
            import ctypes
            self.user32=ctypes.windll.user32
            named={'space':32,'shift':16,'ctrl':17,'alt':18,'tab':9,'enter':13,'escape':27,'left':37,'up':38,'right':39,'down':40}
            self.codes={named[k] if k in named else 111+int(k[1:]) if k.startswith('f') and len(k)>1 else ord(k.upper()):'key:'+k for k in KEYS}
            self.codes.update({1:'mouse:left',2:'mouse:right',4:'mouse:middle'})
    def poll(self):
        if sys.platform=='win32':
            return {name for code,name in self.codes.items() if self.user32.GetAsyncKeyState(code)&0x8000}
        if not sys.platform.startswith('linux'):return set()
        from evdev import InputDevice,list_devices,ecodes as e
        now=monotonic()
        if now>=self.next_scan:
            self.next_scan=now+2
            paths=set(list_devices())
            for path in set(self.devices)-paths:self.devices.pop(path).close()
            for path in paths-set(self.devices):
                try:
                    d=InputDevice(path)
                    keys=set(d.capabilities().get(e.EV_KEY,[]))
                    if 'RL Macro' in d.name or not (e.KEY_A in keys or e.BTN_LEFT in keys):
                        d.close();continue
                    self.devices[path]=d
                except OSError:continue
            if not self.devices and not self.warned:
                print('Global keyboard/mouse triggers unavailable: no readable input devices',file=sys.stderr)
                self.warned=True
        active=set()
        for path,d in list(self.devices.items()):
            try:active.update(self.codes[k] for k in d.active_keys() if k in self.codes)
            except OSError:self.devices.pop(path).close()
        return active
    def close(self):
        for d in self.devices.values():d.close()
        self.devices.clear()
