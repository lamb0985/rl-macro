"""Read supported Unreal Engine input binding records without modifying the game."""
import os
import re
from pathlib import Path

ACTION_NAMES={
 'throttleforward':'Accelerate','throttlereverse':'Brake / Reverse','toggleroll':'Air Roll','secondarycamera':'Ball Camera','jump':'Jump','boost':'Boost','powerslide':'Powerslide','handbrake':'Powerslide',
 'airroll':'Air Roll','airrollleft':'Air Roll Left','airrollright':'Air Roll Right',
 'rollleft':'Air Roll Left','rollright':'Air Roll Right','ballcam':'Ball Camera',
 'ballcamera':'Ball Camera','toggleballcam':'Ball Camera','throttle':'Accelerate',
 'accelerate':'Accelerate','reverse':'Brake / Reverse','brake':'Brake / Reverse',
 'steerleft':'Steer Left','steerright':'Steer Right','pitchup':'Pitch Up',
 'pitchdown':'Pitch Down','yawleft':'Yaw Left','yawright':'Yaw Right'}
PAD={'a':'A','b':'B','x':'X','y':'Y','leftshoulder':'L1','rightshoulder':'R1',
 'lefttrigger':'L2','righttrigger':'R2','lefttriggeraxis':'L2','righttriggeraxis':'R2','leftthumbstick':'LS','rightthumbstick':'RS',
 'back':'BACK','start':'START','dpadup':'UP','dpaddown':'DOWN','dpadleft':'LEFT','dpadright':'RIGHT',
 'leftx':'LX','lefty':'LY','rightx':'RX','righty':'RY',
 'facebuttonbottom':'A','facebuttonright':'B','facebuttonleft':'X','facebuttontop':'Y'}
def normalize(s):
    return re.sub(r'[^a-z0-9]','',s.lower())
def discover():
    home=Path.home()
    docs=[home/'Documents']
    if os.name=='nt':
        docs.extend(Path(os.environ[k])/'Documents' for k in ('OneDrive','OneDriveConsumer') if os.environ.get(k))
    roots=[home/'.local/share/Steam',home/'.steam/steam',home/'.var/app/com.valvesoftware.Steam/.local/share/Steam']
    for root in list(roots):
        try:
            vdf=(root/'steamapps/libraryfolders.vdf').read_text(errors='replace')
            roots.extend(Path(p.replace('\\\\','\\')) for p in re.findall(r'"path"\s*"([^"]+)"',vdf))
        except OSError:pass
    for root in roots:
        users=root/'steamapps/compatdata/252950/pfx/drive_c/users'
        if users.is_dir():docs.extend(p/'Documents' for p in users.iterdir() if p.is_dir())
    for p in docs:
        f=p/'My Games/Rocket League/TAGame/Config/TAInput.ini'
        if f.is_file():return f
    return None
def parse(path, preset='Standard', controller_source='GamepadBindings'):
    """Import one preset only; never merge Steam Input records into KBM."""
    raw=Path(path).read_bytes()
    text=raw.decode('utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig',errors='replace')
    sections={}
    section=''
    for line in text.splitlines():
        line=line.strip()
        if line.startswith('[') and line.endswith(']'):
            section=line[1:-1].casefold()
            continue
        match=re.match(r'\+?(PCBindings|GamepadBindings|SteamInputBindings)\s*=\s*\((.*)\)\s*$',line,re.I)
        if not match:continue
        fields={}
        for k,quoted,bare in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^,()\s]+))',match.group(2)):
            fields[k.lower()]=quoted or bare
        action=ACTION_NAMES.get(normalize(fields.get('action','')))
        if action:sections.setdefault(section,{}).setdefault(match.group(1).casefold(),{})[action]=fields.get('key','')
    name=(preset+' ControlPreset_X').casefold()
    selected=sections.get(name,sections.get('projectx.controlpreset_x',{}))
    controller,keyboard={},{}
    for action,key in selected.get(controller_source.casefold(),{}).items():
        n=normalize(key)
        suffix=re.sub(r'^(xboxtypes|xbox360|gamepad)','',n)
        controller[action]=PAD.get(suffix,'') if n.startswith(('xboxtypes','xbox360','gamepad')) else ''
    aliases={'spacebar':'space','leftshift':'shift','leftcontrol':'ctrl','leftalt':'alt'}
    for action,key in selected.get('pcbindings',{}).items():
        n=normalize(key)
        keyboard[action]=('mouse:'+n.removesuffix('mousebutton') if n.endswith('mousebutton') else 'key:'+aliases.get(n,n)) if n else ''
    return controller,keyboard
