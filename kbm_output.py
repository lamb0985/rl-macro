"""Keyboard output adapter; Linux uses uinput and Windows uses SendInput through ctypes."""
import sys
class KeyboardOutput:
    def __init__(self):
        self.held=set()
        if sys.platform.startswith('linux'):
            from evdev import UInput,ecodes
            self.e=ecodes
            self.pad=UInput({ecodes.EV_KEY:list(set(ecodes.keys)|{ecodes.BTN_LEFT,ecodes.BTN_RIGHT,ecodes.BTN_MIDDLE})},name='RL Macro Virtual Keyboard')
        elif sys.platform=='win32':
            import ctypes
            self.ct=ctypes
        else:raise RuntimeError('Unsupported KBM OS')
    def set(self,key,value,flush=True):
        kind,name=key.split(':',1)
        if sys.platform.startswith('linux'):
            aliases={'ctrl':'LEFTCTRL','shift':'LEFTSHIFT','alt':'LEFTALT'}
            code=getattr(self.e,'BTN_'+name.upper() if kind=='mouse' else 'KEY_'+aliases.get(name,name.upper()))
            self.pad.write(self.e.EV_KEY,code,value)
        else:
            u=self.ct.windll.user32
            if kind=='mouse':
                flags={'left':(2,4),'right':(8,16),'middle':(32,64)}
                u.mouse_event(flags[name][0 if value else 1],0,0,0,0)
            else:
                named={'space':32,'shift':16,'ctrl':17,'alt':18,'tab':9,'enter':13,'escape':27,'left':37,'up':38,'right':39,'down':40}
                vk=named.get(name)
                if vk is None:vk=111+int(name[1:]) if name.startswith('f') and name[1:].isdigit() else ord(name.upper())
                u.keybd_event(vk,0,0 if value else 2,0)
        if value:self.held.add(key)
        else:self.held.discard(key)
        if flush:self.flush()
    def flush(self):
        if sys.platform.startswith('linux'):self.pad.syn()
    def close(self):
        try:
            for key in list(self.held):self.set(key,0)
        finally:
            if sys.platform.startswith('linux'):self.pad.close()
