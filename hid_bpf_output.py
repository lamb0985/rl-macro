"""Experimental native HID-BPF output for a USB DualSense (054c:0ce6).
No uinput, Steam Input, or game-process hooks. The privileged helper owns
an unpinned BPF link and detaches when its stdin closes.
"""
import os
from pathlib import Path
import select
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parent/"hid_bpf"
BUTTONS={"A":(8,0x20),"B":(8,0x40),"X":(8,0x10),"Y":(8,0x80),
         "L1":(9,1),"R1":(9,2),"BACK":(9,16),"START":(9,32),
         "LS":(9,64),"RS":(9,128)}
AXES={"LX":1,"LY":2,"RX":3,"RY":4,"L2":5,"R2":6}
HAT={"UP":(0,-1),"DOWN":(0,1),"LEFT":(-1,0),"RIGHT":(1,0)}
HAT_CODE={(0,-1):0,(1,-1):1,(1,0):2,(1,1):3,(0,1):4,
          (-1,1):5,(-1,0):6,(-1,-1):7,(0,0):8}

def find_device(name,vendor,product):
    if (vendor,product)!=(0x054c,0x0ce6):
        raise RuntimeError("HID-BPF currently supports standard USB DualSense only")
    paths=[]
    for p in Path("/sys/bus/hid/devices").glob("0003:054C:0CE6.*"):
        try:
            if "HID_ID=0003:0000054C:00000CE6" in (p/"uevent").read_text().splitlines():
                paths.append(p)
        except OSError:continue
    if len(paths)!=1:
        raise RuntimeError(f"Expected exactly one USB DualSense; found {len(paths)}. Bluetooth is not supported yet.")
    return str(paths[0])

class ReportState:
    def __init__(self):
        self.mask=bytearray(10)
        self.value=bytearray(10)
        self.hat=set()
    def bits(self,index,mask,value):
        self.mask[index]|=mask
        self.value[index]=(self.value[index]&~mask)|(value&mask)
    def set(self,control,value):
        if control in BUTTONS:
            i,bit=BUTTONS[control]
            self.bits(i,bit,bit if value else 0)
        elif control in AXES:
            i=AXES[control]
            if control in ("L2","R2"):
                if not 0<=value<=255:raise ValueError("Invalid trigger magnitude")
                self.bits(9,4 if control=="L2" else 8,(4 if control=="L2" else 8) if value else 0)
                scaled=value
            else:
                if not -32767<=value<=32767:raise ValueError("Invalid stick magnitude")
                v=-value if control.endswith("Y") else value
                scaled=round((v+32767)*255/65534)
            self.bits(i,255,scaled)
        elif control in HAT:
            if value:self.hat.add(control)
            else:self.hat.discard(control)
            x=int("RIGHT" in self.hat)-int("LEFT" in self.hat)
            y=int("DOWN" in self.hat)-int("UP" in self.hat)
            self.bits(8,15,HAT_CODE[x,y])
        else:raise ValueError("Unsupported HID control "+control)
    def release(self,control):
        if control in BUTTONS:
            i,bit=BUTTONS[control];self.mask[i]&=~bit
        elif control in AXES:
            self.mask[AXES[control]]=0
            if control in ('L2','R2'):self.mask[9]&=~(4 if control=='L2' else 8)
        elif control in HAT:
            self.hat.discard(control)
            if not self.hat:self.mask[8]&=~15
            else:
                x=int('RIGHT' in self.hat)-int('LEFT' in self.hat)
                y=int('DOWN' in self.hat)-int('UP' in self.hat)
                self.bits(8,15,HAT_CODE[x,y])
        else:raise ValueError('Unsupported HID control '+control)
    def frame(self):
        return bytes(self.mask+self.value)

class PhysicalOutput:
    def __init__(self,path):
        self.proc=None
        self.state=ReportState()
        helper=ROOT/"loader"
        if not helper.is_file():
            log=ROOT/"build.log"
            with log.open("w") as out:
                rc=subprocess.run([sys.executable,str(ROOT/"build.py")],stdout=out,stderr=subprocess.STDOUT).returncode
            if rc:raise RuntimeError(f"HID-BPF build failed; see {log}")
        if os.geteuid()==0:
            cmd=[str(helper),path]
        else:
            pkexec=shutil.which("pkexec")
            if not pkexec:raise RuntimeError("pkexec unavailable; privileged HID-BPF helper required")
            cmd=[pkexec,str(helper),path]
        self.log=(ROOT/"loader.log").open("w")
        try:
            self.proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,bufsize=0)
            self.expect(b"READY",120)
        except BaseException:
            self.close()
            raise
    def expect(self,expected,timeout):
        ready,_,_=select.select([self.proc.stdout],[],[],timeout)
        if not ready or self.proc.stdout.readline().strip()!=expected:
            raise RuntimeError("HID-BPF helper failed or timed out; see "+str(ROOT/"loader.log"))
    def set(self,c,v,flush=True):
        self.state.set(c,v)
        if flush:self.flush()
    def release(self,c,flush=True):
        self.state.release(c)
        if flush:self.flush()
    def flush(self):
        self.proc.stdin.write(self.state.frame())
        self.proc.stdin.flush()
        self.expect(b"OK",2)
    def clear(self):
        self.state=ReportState()
        self.flush()
    def alive(self):
        return self.proc is not None and self.proc.poll() is None
    def close(self):
        try:
            if self.proc:
                # EOF is the normal detach path; no BPF objects are pinned.
                try:self.proc.stdin.close()
                except OSError:pass
                try:self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    # Do not attempt to signal a root helper from unprivileged UI.
                    # Closing stdin still requests detach.
                    raise RuntimeError("HID-BPF helper has not confirmed detach")
                finally:self.proc.stdout.close()
        finally:self.log.close()
