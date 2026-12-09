"""Strict Keyran AMC XML to RL Macro JSON conversion (no playback)."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

HID = {4+i:"key:"+chr(97+i) for i in range(26)}
HID.update({30+i:"key:"+c for i,c in enumerate("1234567890")})
HID.update({40:"key:enter",41:"key:esc",42:"key:backspace",43:"key:tab",44:"key:space",45:"key:minus",46:"key:equal",47:"key:leftbrace",48:"key:rightbrace",49:"key:backslash",51:"key:semicolon",52:"key:apostrophe",53:"key:grave",54:"key:comma",55:"key:dot",56:"key:slash",57:"key:capslock",70:"key:sysrq",71:"key:scrolllock",72:"key:pause",73:"key:insert",74:"key:home",75:"key:pageup",76:"key:delete",77:"key:end",78:"key:pagedown",79:"key:right",80:"key:left",81:"key:down",82:"key:up",224:"key:leftctrl",225:"key:leftshift",226:"key:leftalt",227:"key:leftmeta",228:"key:rightctrl",229:"key:rightshift",230:"key:rightalt",231:"key:rightmeta"})
HID.update({58+i:"key:f"+str(i+1) for i in range(12)})
ALIASES={"key:leftshift":"key:shift","key:leftctrl":"key:ctrl","key:leftalt":"key:alt","key:escape":"key:esc","key:return":"key:enter"}
def normalize(key):
    key=(key or "").strip().lower()
    return ALIASES.get(key,key)

def parse(path):
    path=Path(path)
    if path.stat().st_size>4*1024*1024:
        raise ValueError("AMC exceeds 4 MiB")
    raw=path.read_bytes()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("XML declarations with entities are not supported")
    root=ET.fromstring(raw)
    macro=root.find("DefaultMacro") if root.tag=="Root" else None
    if macro is None:
        raise ValueError("Expected Keyran Root/DefaultMacro XML")
    if (macro.findtext("KeyUp/Syntax") or "").strip():
        raise ValueError("Separate trigger-release sequences are not supported")
    if (macro.findtext("GUIOption/RepeatType") or "0").strip()!="0":
        raise ValueError("Unsupported AMC trigger repeat mode")
    syntax=(macro.findtext("KeyDown/Syntax") or "").strip()
    commands=[]
    for n,line in enumerate(syntax.splitlines(),1):
        line=line.strip()
        if not line:continue
        match=re.fullmatch(r"Key(Down|Up)\s+(\d+)\s+1",line,re.I)
        if match:
            code=int(match[2])
            if code not in HID:raise ValueError(f"Line {n}: unsupported HID key {code}")
            commands.append((n,"press" if match[1].lower()=="down" else "release",HID[code]))
            continue
        match=re.fullmatch(r"(Left|Right|Middle)(Down|Up)\s+1",line,re.I)
        if match:
            commands.append((n,"press" if match[2].lower()=="down" else "release","mouse:"+match[1].lower()))
            continue
        match=re.fullmatch(r"Delay\s+(\d+)(?:\s+ms)?",line,re.I)
        if match:
            delay=int(match[1])
            if delay>60000:raise ValueError(f"Line {n}: delay exceeds 60000 ms")
            commands.append((n,"delay",delay));continue
        match=re.fullmatch(r"GoWhile\s+(\d+)\s+(\d+)",line,re.I)
        if match:
            commands.append((n,"loop",(int(match[1]),int(match[2]))));continue
        raise ValueError(f"Line {n}: unsupported instruction {line}")
    if not commands:raise ValueError("Empty AMC sequence")
    return commands,(macro.findtext("Description") or "").strip()

def candidates(commands,bindings):
    keys=dict.fromkeys(v for _,op,v in commands if op in ("press","release"))
    return {k:[a for a,b in bindings.items() if normalize(b)==normalize(k)] for k in keys}

def convert(commands,mapping,name,allow_loop_approximation=False):
    rows=[];initial=0;repeat=None;leading=False
    for n,op,v in commands:
        if op=="loop":
            if not allow_loop_approximation:
                raise ValueError(f"Line {n}: GoWhile requires explicit approval for conversion to repeat-until-stopped")
            # Existing Horse Dash 100% preset uses the first GoWhile target
            # (zero-based source instruction 20) as the repeating input.
            if n!=commands[next(i for i,c in enumerate(commands) if c[1]=="loop")][0]:
                raise ValueError("Unexpected loop structure")
            target,count=v
            prefix=[c for c in commands if c[0]<n]
            tail=[c for c in commands if c[0]>=n]
            if not (target==20 and count==9999999 and len(prefix)==28 and all(c[1]==("loop" if i%2==0 else "delay") and c[2]==((20+i,9999999) if i%2==0 else 9) for i,c in enumerate(tail))):
                raise ValueError("Unsupported GoWhile structure; no loop was converted")
            repeat=sum(c[1] in ("press","release") for c in prefix[:target])
            break
        if op=="delay":
            if rows:
                if "delay" in rows[-1]:
                    if v==0 or rows[-1]["delay"]==0:raise ValueError(f"Line {n}: consecutive delays including zero cannot be represented exactly")
                    rows[-1]["delay"]+=v
                else:rows[-1]["delay"]=v
                if rows[-1]["delay"]>60000:raise ValueError("Combined delay exceeds 60000 ms")
            else:
                if v==0:raise ValueError("Leading explicit zero cannot be represented exactly")
                initial+=v
                if initial>60000:raise ValueError("Initial delay exceeds 60000 ms")
            continue
        if not mapping.get(v):raise ValueError(f"Line {n}: choose an action for {v}")
        rows.append({"control":mapping[v],"action":op})
    if not rows:raise ValueError("No input instructions")
    profile={"name":name,"steps":rows,"initial_delay":initial}
    if repeat is not None:profile["repeat_from"]=repeat
    return profile
