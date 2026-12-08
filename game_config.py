"""Read supported Unreal Engine input binding records without modifying the game."""
import os
import re
from pathlib import Path

ACTION_NAMES={
 'jump':'Jump','boost':'Boost','powerslide':'Powerslide','handbrake':'Powerslide',
 'airroll':'Air Roll','airrollleft':'Air Roll Left','airrollright':'Air Roll Right',
 'rollleft':'Air Roll Left','rollright':'Air Roll Right','ballcam':'Ball Camera',
 'ballcamera':'Ball Camera','toggleballcam':'Ball Camera','throttle':'Accelerate',
 'accelerate':'Accelerate','reverse':'Brake / Reverse','brake':'Brake / Reverse',
 'steerleft':'Steer Left','steerright':'Steer Right','pitchup':'Pitch Up',
 'pitchdown':'Pitch Down','yawleft':'Yaw Left','yawright':'Yaw Right'}
PAD={'a':'A','b':'B','x':'X','y':'Y','leftshoulder':'L1','rightshoulder':'R1',
 'lefttrigger':'L2','righttrigger':'R2','leftthumbstick':'LS','rightthumbstick':'RS',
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
def parse(path):
    controller,keyboard={},{}
    text=Path(path).read_bytes()
    text=text.decode('utf-16' if text.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig',errors='replace')
    for line in text.splitlines():
        if line.lstrip().startswith((';','#','-')):continue
        fields={k.lower():v.strip() for k,v in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^,()\s]+))', '')} if False else {}
        for k,quoted,bare in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^,()\s]+))',line):
            fields[k.lower()]=quoted or bare
        action=ACTION_NAMES.get(normalize(fields.get('actionname',fields.get('command',fields.get('name','')))))
        key=fields.get('key','')
        if not action or not key:continue
        n=normalize(key)
        if n.startswith(('xbox360','gamepad')):
            suffix=re.sub(r'^(xbox360|gamepad)','',n)
            if suffix in PAD:controller[action]=PAD[suffix]
        elif n.endswith('mousebutton'):
            keyboard[action]='mouse:'+n.removesuffix('mousebutton')
        else:keyboard[action]='key:'+key.lower()
    return controller,keyboard
