"""Persistent keyboard and mouse output; Linux uses separate uinput devices."""
from time import monotonic, sleep
import os

def linux_code(e,key):
    kind,name=key.split(':',1)
    aliases={'ctrl':'LEFTCTRL','shift':'LEFTSHIFT','alt':'LEFTALT','escape':'ESC'}
    return getattr(e,'BTN_'+name.upper() if kind=='mouse' else 'KEY_'+aliases.get(name,name.upper()))
import sys
class KeyboardOutput:
    def __init__(self):
        self.held=set()
        if sys.platform.startswith('linux'):
            from evdev import UInput,ecodes
            self.e=ecodes
            # Advertise a complete conventional keyboard, including punctuation and
            # backspace needed by udev input_id's keyboard classification heuristic.
            # Do not advertise power, sleep, media, mouse or gamepad buttons.
            keys=list(range(ecodes.KEY_ESC,ecodes.KEY_KPDOT+1))
            keys += [ecodes.KEY_F11,ecodes.KEY_F12,ecodes.KEY_RIGHTCTRL,ecodes.KEY_RIGHTALT,ecodes.KEY_LEFTMETA,ecodes.KEY_RIGHTMETA,ecodes.KEY_HOME,ecodes.KEY_END,ecodes.KEY_PAGEUP,ecodes.KEY_PAGEDOWN,ecodes.KEY_INSERT,ecodes.KEY_DELETE,ecodes.KEY_UP,ecodes.KEY_DOWN,ecodes.KEY_LEFT,ecodes.KEY_RIGHT,ecodes.KEY_KPENTER,ecodes.KEY_KPSLASH,ecodes.KEY_102ND]
            self.pad=None;self.mouse=None;self.dirty=set()
            try:
                self.pad=UInput({ecodes.EV_KEY:sorted(set(keys))},name='RL Macro Virtual Keyboard')
                self.mouse=UInput({ecodes.EV_KEY:[ecodes.BTN_LEFT,ecodes.BTN_RIGHT,ecodes.BTN_MIDDLE],ecodes.EV_REL:[ecodes.REL_X,ecodes.REL_Y,ecodes.REL_WHEEL]},name='RL Macro Virtual Mouse')
                self.wait_ready()
            except Exception:
                self.close()
                raise
        elif sys.platform=='win32':
            import ctypes
            self.ct=ctypes
        else:raise RuntimeError('Unsupported KBM OS')
    def wait_ready(self):
        """Wait for both devices to be readable and classified before playback."""
        import subprocess
        deadline=monotonic()+5
        pending=[(self.pad,'ID_INPUT_KEYBOARD=1'),(self.mouse,'ID_INPUT_MOUSE=1')]
        last={}
        while pending and monotonic()<deadline:
            remaining=[]
            for pad,tag in pending:
                try:
                    path=pad.device.path
                    props=subprocess.run(['udevadm','info','--query=property','--name',path],capture_output=True,text=True,timeout=1)
                    lines=set(props.stdout.splitlines())
                    last[tag]=f'{path}: readable={os.access(path,os.R_OK)}, udev rc={props.returncode}, properties='+', '.join(sorted(x for x in lines if x.startswith(('ID_INPUT','ID_PROCESSING','STEAMOS_POWER_BUTTON'))))
                    if not os.access(path,os.R_OK) or props.returncode or tag not in lines or 'ID_PROCESSING=1' in lines:
                        remaining.append((pad,tag))
                except (OSError,subprocess.TimeoutExpired) as e:
                    last[tag]=str(e)
                    remaining.append((pad,tag))
            pending=remaining
            if pending:sleep(.05)
        if pending:raise RuntimeError('Virtual input device initialization timed out: '+'; '.join(tag+' ('+last.get(tag,'not observed')+')' for _,tag in pending))
    def set(self,key,value,flush=True):
        kind,name=key.split(':',1)
        if sys.platform.startswith('linux'):
            pad=self.mouse if kind=='mouse' else self.pad
            pad.write(self.e.EV_KEY,linux_code(self.e,key),value)
            self.dirty.add(pad)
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
        if sys.platform.startswith('linux'):
            for pad in list(self.dirty):
                pad.syn();self.dirty.discard(pad)
    def clear(self):
        for key in list(self.held):self.set(key,0)
        self.flush()
    def close(self):
        try:self.clear()
        finally:
            if sys.platform.startswith('linux'):
                try:
                    if self.mouse:self.mouse.close()
                finally:
                    if self.pad:self.pad.close()
