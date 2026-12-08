"""Experimental injection into an existing Linux evdev gamepad, never uinput."""
import os

def find_device(name,vendor,product):
    from evdev import InputDevice,list_devices,ecodes as e
    candidates=[]
    denied=[]
    for path in list_devices():
        try:d=InputDevice(path)
        except OSError as exc:
            denied.append(str(exc));continue
        try:
            caps=d.capabilities(absinfo=False)
            keys=caps.get(e.EV_KEY,[])
            axes=caps.get(e.EV_ABS,[])
            if e.BTN_SOUTH not in keys or e.ABS_X not in axes or e.ABS_Y not in axes:continue
            if vendor and d.info.vendor!=vendor:continue
            if product and d.info.product!=product:continue
            if 'virtual' in d.name.lower() or 'RL Macro' in d.name:continue
            candidates.append((path,d.name))
        finally:d.close()
    if len(candidates)!=1:
        raise RuntimeError('Cannot identify one physical gamepad for '+name+': '+str(candidates)+(' | inaccessible devices: '+str(denied) if denied else ''))
    return candidates[0][0]

class PhysicalOutput:
    def __init__(self,path):
        from evdev import InputDevice,ecodes as e
        self.e=e
        self.pad=InputDevice(path)
        try:
            import fcntl
            if fcntl.fcntl(self.pad.fd,fcntl.F_GETFL)&os.O_ACCMODE != os.O_RDWR:
                raise PermissionError('Write access required to '+path)
            caps=self.pad.capabilities(absinfo=False)
            self.keys=set(caps.get(e.EV_KEY,[]))
            self.axes=set(caps.get(e.EV_ABS,[]))
            self.buttons=dict(zip(('A','B','X','Y','L1','R1','BACK','START','LS','RS','UP','DOWN','LEFT','RIGHT'),
                (e.BTN_SOUTH,e.BTN_EAST,e.BTN_WEST,e.BTN_NORTH,e.BTN_TL,e.BTN_TR,e.BTN_SELECT,e.BTN_START,e.BTN_THUMBL,e.BTN_THUMBR,e.BTN_DPAD_UP,e.BTN_DPAD_DOWN,e.BTN_DPAD_LEFT,e.BTN_DPAD_RIGHT)))
            self.axis_codes=dict(zip(('LX','LY','RX','RY','L2','R2'),(e.ABS_X,e.ABS_Y,e.ABS_RX,e.ABS_RY,e.ABS_Z,e.ABS_RZ)))
            self.touched={}
        except Exception:
            self.pad.close();raise
    def write(self,typ,code,value):
        key=(typ,code)
        if key not in self.touched:
            self.touched[key]=self.pad.absinfo(code).value if typ==self.e.EV_ABS else int(code in self.pad.active_keys())
        self.pad.write(typ,code,value)
    def set(self,c,v,flush=True):
        e=self.e
        if c in self.buttons and self.buttons[c] in self.keys:
            self.write(e.EV_KEY,self.buttons[c],int(bool(v)))
        elif c in ('UP','DOWN','LEFT','RIGHT'):
            code=e.ABS_HAT0Y if c in ('UP','DOWN') else e.ABS_HAT0X
            if code not in self.axes:raise RuntimeError('Unsupported D-pad control '+c)
            self.write(e.EV_ABS,code,(-1 if c in ('UP','LEFT') else 1) if v else 0)
        elif c in self.axis_codes:
            code=self.axis_codes[c]
            if code not in self.axes:raise RuntimeError('Unsupported physical axis '+c)
            info=self.pad.absinfo(code)
            fraction=v/255 if c in ('L2','R2') else (32767+(-v if c in ('LY','RY') else v))/65534
            self.write(e.EV_ABS,code,round(info.min+fraction*(info.max-info.min)))
        else:raise RuntimeError('Unsupported physical control '+c)
        if flush:self.flush()
    def flush(self):self.pad.syn()
    def close(self):
        try:
            for (typ,code),value in self.touched.items():self.pad.write(typ,code,value)
            self.flush()
        finally:self.pad.close()
