"""Qt-native embedded physics visualization, with isolated offline simulation."""
import json
import math
from pathlib import Path
from PySide6.QtCore import Qt,QProcess,QTimer,QPointF
from PySide6.QtGui import QColor,QPainter,QPen,QPolygonF
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton,QHBoxLayout

class ArenaCanvas(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.state=None
        self.setMinimumHeight(260)
    def paintEvent(self,event):
        painter=QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(),QColor("#1e2029"))
        if not self.state:
            painter.setPen(QColor("#f8f8f2"))
            painter.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,"Waiting for RocketSim physics")
            return
        state=self.state
        pos=state["position"]
        # Fixed isometric camera following the car's horizontal position.
        scale=min(self.width()/1250,self.height()/850)
        def project(v):
            x,y,z=v[0]-pos[0],v[1]-pos[1],v[2]
            return QPointF(self.width()*.5+(x-y)*.707*scale,self.height()*.60+(x+y)*.36*scale-z*.86*scale)
        painter.setPen(QPen(QColor("#44475a"),1))
        for i in range(-6,7):
            x=math.floor(pos[0]/150)*150+i*150
            y=math.floor(pos[1]/150)*150+i*150
            painter.drawLine(project((x,pos[1]-900,0)),project((x,pos[1]+900,0)))
            painter.drawLine(project((pos[0]-900,y,0)),project((pos[0]+900,y,0)))
        painter.setPen(QPen(QColor("#6272a4"),2))
        painter.drawLine(project((pos[0]-80,pos[1],0)),project((pos[0]+80,pos[1],0)))
        painter.drawLine(project((pos[0],pos[1]-80,0)),project((pos[0],pos[1]+80,0)))
        axes=state["axes"]
        def vertex(x,y,z):
            return [pos[k]+axes[0][k]*x+axes[1][k]*y+axes[2][k]*z for k in range(3)]
        verts=[vertex(x,y,z) for z in (-14,22) for y in (-43,43) for x in (-60,60)]
        faces=[([0,1,3,2],"#6272a4"),([0,1,5,4],"#55618c"),([2,3,7,6],"#7986b8"),([0,2,6,4],"#44475a"),([1,3,7,5],"#8be9fd"),([4,5,7,6],"#bd93f9")]
        # Draw far faces first in the orthographic view.
        def depth(face):
            return sum(verts[i][0]+verts[i][1]+verts[i][2]*.84 for i in face[0])/4
        for indices,color in sorted(faces,key=depth):
            painter.setBrush(QColor(color));painter.setPen(QPen(QColor("#282a36"),1))
            painter.drawPolygon(QPolygonF([project(verts[i]) for i in indices]))
        painter.setPen(QPen(QColor("#ffb86c"),3))
        painter.drawLine(project(vertex(0,0,23)),project(vertex(95,0,23)))
        painter.setPen(QColor("#f8f8f2"))
        speed=math.hypot(*state["velocity"])
        painter.drawText(12,23,f"BOOST {state['boost']:.0f}%  /  INFINITE     SPEED {speed:.0f} uu/s")
        painter.drawText(12,self.height()-12,"RocketSim • 120 Hz • vehicle collision-box view")

class SimulationPreview(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.canvas=ArenaCanvas();layout.addWidget(self.canvas)
        self.status=QLabel("Starting offline simulation…");layout.addWidget(self.status)
        self.process=QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read_state)
        self.process.readyReadStandardError.connect(self.read_error)
        self.process.errorOccurred.connect(lambda _:self.status.setText("RocketSim unavailable: "+self.process.errorString()))
        self.process.finished.connect(lambda *_:self.status.setText("Offline simulation stopped"))
        self.buffer=b"";self.ready=False;self.pending=False;self.running=False;self.tick=0;self.plan=[];self.edges=[]
        self.timer=QTimer(self);self.timer.setInterval(16);self.timer.timeout.connect(self.advance)
        root=Path.home()/".local/share/rl-simulation"
        worker=Path(__file__).resolve().with_name("simulation_worker.py")
        py=root/".venv/bin/python"
        if py.is_file() and worker.is_file():
            self.process.start(str(py),["-u",str(worker)])
        else:self.status.setText("RocketSim unavailable. Run the main Linux setup script.")
    def read_error(self):
        message=bytes(self.process.readAllStandardError()).decode(errors="replace").strip()
        if message:self.status.setText(message[-250:])
    def read_state(self):
        self.buffer+=bytes(self.process.readAllStandardOutput())
        while b"\n" in self.buffer:
            line,self.buffer=self.buffer.split(b"\n",1)
            try:state=json.loads(line)
            except ValueError:continue
            self.pending=False
            if "error" in state:
                self.running=False;self.timer.stop();self.status.setText("RocketSim: "+state["error"]);continue
            self.ready=True;self.canvas.state=state;self.canvas.update()
            if not self.running:self.status.setText("Ready • offline physics • 100% unlimited boost")
    def send(self,request):
        self.pending=True
        self.process.write((json.dumps(request)+"\n").encode())
    def start(self,profile,zero_ms,bindings):
        if not self.ready or self.pending:
            self.status.setText("RocketSim is not ready. Try again after initialization.");return
        # Replay logical states on the engine's fixed time grid. This is an
        # offline preview, independent of OS input delivery.
        self.edges=[];elapsed=float(profile.get("initial_delay",0))
        for row in profile["steps"]:
            action=row["control"]
            if action!="Delay":
                edge=row.get("action")
                if edge not in ("press","release"):
                    self.status.setText("Preview supports logical PRESS/RELEASE sequences only");return
                if action not in bindings:
                    self.status.setText("Preview does not support raw control "+action);return
                self.edges.append((elapsed,action,edge=="press"))
            delay=float(row.get("delay",0));elapsed+=delay if delay else zero_ms
        self.end_tick=math.ceil(elapsed*.12)+120
        self.active=set();self.tick=0;self.cursor=0;self.running=True
        self.send({"reset":True});self.timer.start()
        self.status.setText("Simulating logical inputs • independent of OS capture")
    def controls(self):
        a=self.active
        diff=lambda p,n:float(p in a)-float(n in a)
        return dict(throttle=diff("Accelerate","Brake / Reverse"),steer=diff("Steer Right","Steer Left"),pitch=diff("Pitch Down","Pitch Up"),yaw=diff("Yaw Right","Yaw Left")+diff("Steer Right","Steer Left") if not ("Yaw Right" in a or "Yaw Left" in a) else diff("Yaw Right","Yaw Left"),roll=diff("Air Roll Right","Air Roll Left"),jump="Jump" in a,boost="Boost" in a,handbrake="Powerslide" in a)
    def advance(self):
        if not self.running or self.pending:return
        ticks=[]
        for _ in range(2):
            if self.tick>=self.end_tick:break
            elapsed=self.tick*1000/120
            while self.cursor<len(self.edges) and self.edges[self.cursor][0]<=elapsed+1e-7:
                _,action,pressed=self.edges[self.cursor];self.cursor+=1
                if pressed:self.active.add(action)
                else:self.active.discard(action)
            ticks.append(self.controls());self.tick+=1
        if ticks:self.send({"ticks":ticks})
        else:
            self.stop();self.status.setText("Preview finished • 120 Hz sampled logical sequence")
    def stop(self):
        self.running=False;self.timer.stop()
    def shutdown(self):
        self.stop()
        if self.process.state()!=QProcess.ProcessState.NotRunning:
            self.process.closeWriteChannel()
            if not self.process.waitForFinished(300):
                self.process.terminate()
                if not self.process.waitForFinished(300):self.process.kill();self.process.waitForFinished(300)
