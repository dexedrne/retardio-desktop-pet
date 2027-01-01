#!/usr/bin/env python3
"""Retardio desktop pet for macOS and Linux. (Windows uses RetardioPet.cs.)"""
import json, re, socket, ctypes, ctypes.util, math, os, random, shutil, subprocess, sys, tempfile, threading, time

MAC, LINUX = sys.platform == "darwin", sys.platform.startswith("linux")
# Wayland doesn't let apps place their own windows, so go through XWayland there.
if LINUX and os.environ.get("DISPLAY"):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

import playback
from market import Market
from preferences import Preferences
from PySide6.QtCore import QEvent, QLockFile, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QActionGroup, QColor, QCursor, QFont, QFontMetricsF, QGuiApplication,
                           QImage, QMouseEvent, QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

VERSION = "1.6.0"  # keep the same as Version in RetardioPet.cs
LATEST = "https://github.com/dexedrne/retardio-desktop-pet/releases/latest"
HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
ASPECT, SIDE, TOP = 1, 50, 74
SIZES = {"Small": 150, "Medium": 230, "Large": 340}
with open(os.path.join(HERE, "characters.txt"), encoding="utf-8") as f:
    CHARACTERS = dict(line.strip().split(" ", 1) for line in f if line.strip())
DANCES = ("Hoedown", "Robot", "Disco Point", "Barn Spin", "Hype Shuffle", "Side Swing", "Dab Freeze", "Arm Roll", "Moon Glide", "Victory Hop")
MOVES = {2: "Wave", 3: "Classic Dance", 4: "Cheer", **dict(enumerate(DANCES, 9))}
NAP_AFTER = 180  # seconds
POKES = ["gm cousin", "fist bump", "nice!", "love u cousin", "we ride"]
with open(os.path.join(HERE, "quotes.txt"), encoding="utf-8") as f:
    IDLE = [line.strip() for line in f if line.strip()]
DROPS = ["wheee", "oof", "do that again", "i'm ok!"]


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def outside_env():
    """The packaged app points LD_LIBRARY_PATH at its own libraries, which breaks other programs."""
    env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
    if os.environ.get("LD_LIBRARY_PATH_ORIG"):
        env["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH_ORIG"]
    return env


def newest():
    """The newest version number on GitHub, like "1.3.0", or None if it can't be known right now."""
    try:
        r = subprocess.run(["curl", "-sI", "-m", "15", "-A", "RetardioPet", "-o", os.devnull, "-w", "%{redirect_url}", LATEST],
                           capture_output=True, text=True, timeout=20, env=outside_env())
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip().rpartition("/tag/v")[2] if "/tag/v" in r.stdout else None


def newer(a, b):
    try:
        return tuple(map(int, a.split("."))) > tuple(map(int, b.split(".")))
    except (AttributeError, ValueError):
        return False


class XRect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short), ("w", ctypes.c_ushort), ("h", ctypes.c_ushort)]


class XIdle(ctypes.Structure):
    _fields_ = [("window", ctypes.c_ulong), ("state", ctypes.c_int), ("kind", ctypes.c_int),
                ("since", ctypes.c_ulong), ("idle", ctypes.c_ulong), ("mask", ctypes.c_ulong)]


class Desktop:
    """The few things Qt can't do: idle time, and letting clicks through the see-through parts."""

    def __init__(self):
        self.dpy = self.xext = self.xss = self.objc = self.cg = None
        try:
            if MAC:
                self.objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
                self.objc.sel_registerName.restype = ctypes.c_void_p
                self.objc.sel_registerName.argtypes = [ctypes.c_char_p]
                self.cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
                self.cg.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
                self.cg.CGEventSourceSecondsSinceLastEventType.argtypes = [ctypes.c_int32, ctypes.c_uint32]
            elif LINUX and QGuiApplication.platformName() == "xcb":
                x = self.x = ctypes.CDLL("libX11.so.6")
                x.XOpenDisplay.restype = ctypes.c_void_p
                x.XDefaultRootWindow.restype = ctypes.c_ulong
                x.XDefaultRootWindow.argtypes = x.XFlush.argtypes = [ctypes.c_void_p]
                self.dpy = x.XOpenDisplay(None)
                self.xext = ctypes.CDLL("libXext.so.6")
                self.xext.XShapeCombineRectangles.argtypes = [
                    ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                    ctypes.POINTER(XRect), ctypes.c_int, ctypes.c_int, ctypes.c_int]
                # XWayland can't see typing in other apps, so idle time is only trusted on real X11
                if os.environ.get("XDG_SESSION_TYPE") != "wayland":
                    self.xss = ctypes.CDLL("libXss.so.1")
                    self.xss.XScreenSaverQueryInfo.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(XIdle)]
        except OSError:
            pass  # a missing library only loses that one nicety

    def idle(self):
        """Seconds since the last input, or None if it can't be known."""
        if self.cg:
            return self.cg.CGEventSourceSecondsSinceLastEventType(0, 0xFFFFFFFF)
        if self.xss and self.dpy:
            info = XIdle()
            if self.xss.XScreenSaverQueryInfo(self.dpy, self.x.XDefaultRootWindow(self.dpy), ctypes.byref(info)):
                return info.idle / 1000
        return None

    def _send(self, obj, sel, res, *args):
        types = [ctypes.c_void_p, ctypes.c_void_p] + [t for t, _ in args]
        fn = ctypes.CFUNCTYPE(res, *types)(("objc_msgSend", self.objc))
        return fn(obj, self.objc.sel_registerName(sel), *[v for _, v in args])

    def mac_ignore(self, widget, on):
        win = self._send(int(widget.winId()), b"window", ctypes.c_void_p)
        self._send(win, b"setIgnoresMouseEvents:", None, (ctypes.c_bool, on))

    def mac_ignoring(self, widget):
        win = self._send(int(widget.winId()), b"window", ctypes.c_void_p)
        return self._send(win, b"ignoresMouseEvents", ctypes.c_bool)

    def on_top(self, widget):
        """Whether the system really keeps him on top. None if it can't be checked."""
        if MAC and self.objc:
            win = self._send(int(widget.winId()), b"window", ctypes.c_void_p)
            return self._send(win, b"level", ctypes.c_long) > 0
        if LINUX and shutil.which("xprop"):
            wid = str(int(widget.windowHandle().winId()))
            return "_ABOVE" in subprocess.run(["xprop", "-id", wid, "_NET_WM_STATE"], capture_output=True, text=True, env=outside_env()).stdout
        return None

    def x_shape(self, widget, rects):
        if not (self.xext and self.dpy):
            return False
        arr = (XRect * len(rects))(*[XRect(*r) for r in rects])
        self.xext.XShapeCombineRectangles(self.dpy, int(widget.windowHandle().winId()), 2, 0, 0, arr, len(rects), 0, 0)
        self.x.XFlush(self.dpy)
        return True


class Pet(QWidget):
    def __init__(self, live=True):
        super().__init__()
        self.setWindowTitle("Retardio")
        # A Mac "tool" window always floats, which would make "Always on top" impossible to turn off.
        kind = Qt.Window if MAC else Qt.Tool
        self.setWindowFlags(kind | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_MacAlwaysShowToolWindow):
            self.setAttribute(a)
        self.desk = Desktop()
        self.hypr = None
        self.origin = QPointF()
        if LINUX and os.getenv("HYPRLAND_INSTANCE_SIGNATURE") and "--selftest" not in sys.argv:
            self.hypr = os.path.expandvars("$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket.sock")
        self.perch = None
        self.screen_area = QRectF(QGuiApplication.primaryScreen().availableGeometry())
        self.color = next(iter(CHARACTERS))
        self.renderer = ctypes.CDLL(os.path.join(HERE, "model.so"))
        self.renderer.bindRig.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        self.renderer.drawRig.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_int]
        self.renderer.drawRig.restype = None
        self.renderer.kickRig.argtypes = [ctypes.c_float, ctypes.c_float]
        self.renderer.kickRig.restype = None
        self.spoke_on_impact = False
        self.pixels = ctypes.create_string_buffer(448 * 448 * 4)
        self.frame = QImage(self.pixels, 448, 448, QImage.Format_ARGB32)
        self.playing = False
        self.playlist = []
        self.music_clip = self.next_dance = 0
        self.clip = self.action = self.action_until = self.draw_at = 0
        self.running = False
        self.t = 0.0; self.vx = self.vy = 0.0; self.x_ = self.y_ = 0.0; self.pet_h = 0
        self.blink_at, self.blink_t = 2.0, -1.0
        self.happy_until = self.bubble_until = self.z_at = 0.0
        self.think_at, self.land, self.target = 5.0, 9.0, 0.0
        self.walking = self.dragging = self.moved = self.asleep = self.manual = False
        self.wander, self.face_to = True, 1
        self.sx = self.sy = 1.0; self.angle = self.hop = 0.0
        self.last_dx = self.last_dy = 0.0; self.grab_at = None
        self.face, self.bubble, self.bits, self.ignoring, self.shaped = "open", "", [], None, None
        self.update_to, self.told = None, False
        self.prefs = Preferences(self, live, IDLE, POKES, DROPS)
        self.build_menu(); self.choose_bro(self.color); self.resize_pet(SIZES["Medium"], first=True)
        self.clock = time.monotonic(); self.idle_at = 0.0
        self.timer = QTimer(self); self.timer.setTimerType(Qt.PreciseTimer); self.timer.timeout.connect(self.tick)
        if live:
            app = QGuiApplication.instance()
            app.screenRemoved.connect(self.display_changed)
            app.screenAdded.connect(self.display_changed)
            self.timer.start(16)

    # --- geometry
    def pointer(self, fallback):
        if self.hypr:
            try:
                with socket.socket(socket.AF_UNIX) as conn:
                    conn.settimeout(.012)
                    conn.connect(self.hypr)
                    conn.sendall(b"j/cursorpos")
                    xy = json.loads(conn.recv(1024))
                    return QPointF(xy["x"], xy["y"]) - self.origin
            except (OSError, ValueError, KeyError):
                pass
        return fallback

    def display_changed(self, _):
        QTimer.singleShot(300, self.fit_display)

    def fit_display(self):
        self.displays = self.screens()
        center = QRectF(self.geometry()).center()
        self.screen_area = next((a for a in self.displays if a.contains(center)), self.displays[0])
        if self.perch is not None:
            self.perch = clamp(self.y_ + self.height(), self.area.top() + self.pet_h, self.area.bottom())
        self.walking = False
        self.y_ = self.floor
        self.place()

    def screens(self):
        # XWayland can report the wrong offset for vertically staggered monitors.
        if self.hypr:
            try:
                monitors = json.loads(subprocess.check_output(["hyprctl", "monitors", "-j"], timeout=.5, env=outside_env()))
                areas = []
                for m in monitors:
                    w, h = m["width"], m["height"]
                    if m["transform"] % 2:
                        w, h = h, w
                    areas.append(QRectF(m["x"], m["y"], w/m["scale"], h/m["scale"]))
                if areas:
                    # XWayland starts at the virtual desktop origin, even after undocking.
                    self.origin = QPointF(min(a.left() for a in areas), min(a.top() for a in areas))
                    return [a.translated(-self.origin) for a in areas]
            except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
                pass
        self.origin = QPointF()
        return [QRectF(screen.availableGeometry()) for screen in QGuiApplication.screens()]

    area = property(lambda s: s.screen_area)
    pet_w = property(lambda s: s.pet_h * ASPECT)
    floor = property(lambda s: min(s.area.bottom(), s.perch if s.perch is not None else s.area.bottom()) - s.height())
    min_x = property(lambda s: s.area.left() - SIDE)
    max_x = property(lambda s: s.area.right() - s.width() + SIDE)

    def resize_pet(self, h, first=False):
        mid = self.x_ + self.width() / 2
        if first:
            self.displays = self.screens()
            cursor = self.pointer(QPointF(QCursor.pos()))
            self.screen_area = self.display_at(cursor)
        self.pet_h = h
        self.setFixedSize(round(self.pet_w + SIDE * 2), h + TOP)
        self.x_ = self.area.left() + 60 if first else mid - self.width() / 2
        self.y_ = self.floor; self.vx = self.vy = 0.0; self.walking = False; self.shaped = None
        self.place()

    def display_at(self, pos):
        # Use the nearest work area even over a panel or a gap between displays.
        def distance(a):
            dx = max(0, a.left() - pos.x(), pos.x() - a.right())
            dy = max(0, a.top() - pos.y(), pos.y() - a.bottom())
            return dx * dx + dy * dy
        return min(self.displays, key=distance)

    def place(self, crossing=False):
        if not self.dragging and not crossing:
            self.x_ = clamp(self.x_, self.min_x, self.max_x)
        self.move(round(self.x_), round(self.y_))

    def solid(self, p):
        x = int((p.x() - SIDE) * 448 / self.pet_w)
        y = int((p.y() - TOP + self.hop) * 448 / self.pet_h)
        return 0 <= x < 448 and 0 <= y < 448 and self.frame.pixelColor(x, y).alpha() > 20

    def let_clicks_through(self):
        if MAC and self.desk.objc:
            ig = not (self.dragging or self.solid(self.mapFromGlobal(QCursor.pos())))
            if ig != self.ignoring:
                self.ignoring = ig; self.desk.mac_ignore(self, ig)
        elif LINUX:
            if not self.dragging and (self.shaped is None or self.draw_at - self.shaped >= .045):
                self.shaped = self.draw_at
                r = self.devicePixelRatioF()
                mask = self.frame.scaled(80, 80).convertToFormat(QImage.Format_Alpha8)
                alpha = bytes(mask.constBits())
                rects = []
                step = self.pet_h / 80
                for y in range(80):
                    for span in re.finditer(rb"[^\x00]+", alpha[y*80:y*80+80]):
                        rects.append((int((SIDE + span.start()*step)*r), int((TOP-self.hop+y*step)*r),
                                      math.ceil((span.end()-span.start())*step*r), math.ceil(step*r)))
                self.desk.x_shape(self, rects)

    # --- talking, hearts, menu
    def say(self, s, secs):
        self.bubble, self.bubble_until = s, self.t + secs

    def chat(self):
        self.prefs.speak("Idle", 2.5)

    def watch(self):
        """Runs in the background: looks for a new version at start, then once a day."""
        time.sleep(8)
        while True:
            v = newest()
            if newer(v, VERSION):
                self.told, self.update_to = False, v
            time.sleep(3600 if v is None else 86400)

    def get_update(self):
        try:
            subprocess.Popen(["open" if MAC else "xdg-open", LATEST], env=outside_env())
        except OSError:
            self.say("i couldn't open your browser", 4)

    def emit(self, kind, size, x, y, vx, vy):
        self.bits.append([kind, size, x, y, vx, vy, .65 if kind == "★" else 1.5])

    def poke(self):
        self.asleep = self.manual = False
        self.perform(2)
        self.happy_until = self.t + 1.8
        self.prefs.speak("Click", 2.2)
        if not self.prefs.enabled["Hearts"]:
            return
        for _ in range(6):
            self.emit("heart", random.randint(11, 19), SIDE + self.pet_w * random.random(),
                      TOP + self.pet_h * .3 * random.random(), random.randint(-25, 25), -random.randint(35, 65))

    def build_menu(self):
        m = self.menu = QMenu(self)
        self.a_update = m.addAction(""); self.a_update.setVisible(False); self.a_update.triggered.connect(self.get_update)
        characters = m.addMenu("Retardio")
        group = QActionGroup(self)
        for color, label in CHARACTERS.items():
            action = characters.addAction(label)
            action.setCheckable(True); action.setChecked(color == self.color); group.addAction(action)
            action.triggered.connect(lambda _, c=color: self.choose_bro(c))
        actions = m.addMenu("Animations")
        for clip, label in MOVES.items():
            actions.addAction(label).triggered.connect(lambda _, c=clip: self.perform(c))
        self.market = Market(self, m)
        m.addAction("Phrases && behavior…").triggered.connect(self.prefs.edit)
        sizes = m.addMenu("Size"); g = QActionGroup(self)
        for name, h in SIZES.items():
            a = sizes.addAction(name); a.setCheckable(True); a.setChecked(name == "Medium"); g.addAction(a)
            a.triggered.connect(lambda _=False, h=h: self.resize_pet(h))
        self.a_wander = m.addAction("Wander around"); self.a_wander.setCheckable(True); self.a_wander.setChecked(True)
        self.a_wander.toggled.connect(self.set_wander)
        self.a_nap = m.addAction("Take a nap"); self.a_nap.triggered.connect(self.toggle_nap)
        self.a_top = m.addAction("Always on top"); self.a_top.setCheckable(True); self.a_top.setChecked(True)
        self.a_top.toggled.connect(self.set_top)
        m.addSeparator()
        self.a_quit = m.addAction("Bye (quit)"); self.a_quit.triggered.connect(QApplication.quit)
        m.aboutToShow.connect(self.offer_update)
        m.aboutToShow.connect(lambda: self.a_nap.setText("Wake up" if self.asleep else "Take a nap"))

    def choose_bro(self, color):
        with open(os.path.join(HERE, "models", color + ".rig"), "rb") as f:
            self.rig = f.read()
        if not self.renderer.bindRig(self.rig, len(self.rig), 0):
            raise ValueError("Invalid Retardio model")
        self.color = color
        self.shaped = None
        self.render_model(0)
        self.update()

    def perform(self, clip):
        self.walking = self.manual = self.asleep = False
        self.land = 9
        self.action = clip
        self.action_until = self.t + {2: 5.3, 3: 7.95, 4: 9.3}.get(clip, 8)
        self.think_at = max(self.think_at, self.action_until + 1)

    @property
    def music(self):
        return self.playing and self.prefs.enabled["Dance to music"]

    def dance_to_music(self):
        self.walking = False
        if self.t < self.action_until or self.dragging or self.asleep or self.y_ < self.floor - .5 or self.land < 1.6:
            self.next_dance = 0
            return
        if self.t < self.next_dance:
            return
        if not self.playlist:
            self.playlist = list(range(9, 9 + len(DANCES)))
            random.shuffle(self.playlist)
            if self.playlist[-1] == self.music_clip:
                self.playlist[0], self.playlist[-1] = self.playlist[-1], self.playlist[0]
        self.music_clip = self.playlist.pop()
        self.next_dance = self.t + 8

    def render_model(self, dt):
        turn = clamp((QCursor.pos().x() - self.x_ - self.width()/2) / 950, -.29, .29)
        if self.asleep:
            self.clip, turn = 0, .13
        elif self.dragging and self.moved:
            self.clip = 5
        elif self.y_ < self.floor - .5:
            self.clip = 6
        elif self.land < 1.6:
            self.clip = 7
        elif self.walking:
            self.clip, turn = (8 if self.running else 1), .68 * self.face_to
        else:
            self.clip = self.action if self.t < self.action_until else (self.music_clip if self.music else 0)
        blink = 4 if self.asleep else 0
        self.renderer.drawRig(self.pixels, self.clip, dt, turn, blink)
        self.draw_at = self.t

    def offer_update(self):
        self.a_update.setText(f"Get the update ({self.update_to})"); self.a_update.setVisible(bool(self.update_to))

    def set_wander(self, on):
        self.wander, self.walking = on, False
        if on:
            self.perch = None

    def toggle_nap(self):
        self.asleep = self.manual = not self.asleep; self.walking = False

    def set_top(self, on):
        # Set it on the live window. QWidget.setWindowFlag would rebuild the window and lose the click-through shape.
        self.windowHandle().setFlag(Qt.WindowStaysOnTopHint, on); self.ignoring = self.shaped = None

    # --- mouse
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.displays = self.screens()
            pos = self.pointer(e.globalPosition())
            self.native_drag = self.hypr and e.spontaneous()
            self.grab_offset = e.position()
            self.last_move = time.monotonic()
            self.grab_at = pos if self.native_drag else e.globalPosition()
            self.dragging, self.moved, self.walking = True, False, False
            self.action_until = 0
            self.last_dx = self.last_dy = self.vx = self.vy = 0.0
            self.renderer.kickRig(0, 0)

    def mouseMoveEvent(self, e):
        if not self.dragging:
            return
        if not self.native_drag:
            self.move_drag(e.globalPosition())

    def move_drag(self, pos):
        d = pos - self.grab_at
        if d.isNull():
            return
        if not self.moved and abs(d.x()) + abs(d.y()) < 5:
            return
        self.moved, self.asleep, self.manual, self.grab_at = True, False, False, pos
        self.screen_area = self.display_at(pos)
        self.x_, self.y_ = pos.x() - self.grab_offset.x(), pos.y() - self.grab_offset.y()
        now = time.monotonic()
        dt = max(.0001, now - self.last_move)
        keep = math.exp(-dt / .035)
        prev_x, prev_y = self.last_dx, self.last_dy
        self.last_dx = self.last_dx * keep + d.x() * (1 - keep) / min(.035, dt)
        self.last_dy = self.last_dy * keep + d.y() * (1 - keep) / min(.035, dt)
        if abs(self.last_dx - prev_x) + abs(self.last_dy - prev_y) > 120:
            self.renderer.kickRig((self.last_dx - prev_x) * .00055, (self.last_dy - prev_y) * .00055)
        self.last_move = now
        self.place()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.dragging:
            return
        # A quick release can arrive before the next animation tick or move event.
        self.move_drag(self.pointer(e.globalPosition()) if self.native_drag else e.globalPosition())
        self.dragging = False
        if self.moved:
            self.perch = None
            self.y_ = clamp(self.y_, self.area.top() - TOP, self.floor)
            self.place()
            self.launch(time.monotonic() - self.last_move)
        else:
            self.poke()

    def launch(self, pause):
        self.spoke_on_impact = False
        speed = math.hypot(self.last_dx, self.last_dy)
        self.vx = self.vy = 0
        if pause > .075 or speed < 850:
            if LINUX:
                self.perch = self.y_ + self.height()
                self.a_wander.setChecked(False)
            return
        gain = min(1.55, 4400 / speed)
        self.vx = self.last_dx * gain
        self.vy = clamp(self.last_dy * gain, -2850, 3100)
        # Give a sideways flick enough lift to clear the floor.
        if abs(self.vy) < abs(self.vx) * .25:
            self.vy = -max(650, abs(self.vx) * .32)
        self.renderer.kickRig(self.vx * .001, self.vy * .001)

    def impact(self, dx, dy):
        self.renderer.kickRig(dx * .001, dy * .001)
        if abs(dx) + abs(dy) > 2600:
            for i in range(-2, 3):
                self.emit("★", random.randint(16, 23), self.width()/2 + i*self.pet_w*.19,
                          TOP + self.pet_h*.23, i*44, -155 + 25*abs(i))
        if not self.spoke_on_impact and abs(dx) + abs(dy) > 1600:
            self.spoke_on_impact = True
            self.prefs.speak("Landing", 1.8)

    def contextMenuEvent(self, e):
        self.dragging = False; self.menu.popup(e.globalPos())

    # --- animation
    def step(self, dt):
        self.t += dt; t = self.t; fl = self.floor
        air = not self.dragging and self.y_ < fl - .5
        if air or (not self.dragging and self.vy != 0):
            self.vy += 2600 * dt; self.x_ += self.vx * dt; self.y_ += self.vy * dt
            crossing = False
            if not self.min_x <= self.x_ <= self.max_x:
                edge = self.area.left() - 1 if self.x_ < self.min_x else self.area.right() + 1
                mid = self.y_ + TOP + self.pet_h / 2
                for other in self.displays:
                    if other.contains(edge, mid):
                        crossing = True
                        if other.contains(self.x_ + self.width() / 2, mid):
                            self.screen_area = other
                            fl = self.floor
                        break
                if not crossing and (self.vx < 0 if self.x_ < self.min_x else self.vx > 0):
                    self.impact(-1.82 * self.vx, 0)
                    self.vx *= -.82
            ceiling = self.area.top() - TOP
            if self.y_ < ceiling:
                self.y_ = ceiling
                if self.vy < 0:
                    self.impact(0, -1.72 * self.vy)
                    self.vy *= -.72
            if self.y_ >= fl:
                self.y_ = fl
                if self.vy > 350:
                    self.land = 0.0
                    self.impact(0, -1.55 * self.vy)
                self.vy = -self.vy * .56 if self.vy > 600 else 0.0
                self.vx = self.vx * .78 if self.vy else 0.0
            self.place(crossing and self.y_ < fl)
        elif not self.dragging and self.y_ > fl:
            self.y_ = fl; self.place()
        if self.update_to and not (self.told or self.asleep or self.dragging or self.bubble):
            self.told, self.walking, self.think_at = True, False, t + 14
            self.say("a new version of me is out! right-click me", 12)
        if self.music:
            self.dance_to_music()
        else:
            self.next_dance = 0
        if not (self.music or self.asleep or self.dragging or air) and t > self.think_at:
            self.think_at = t + 5 + random.random() * 9; r = random.random()
            if self.wander and r < .55:
                self.target = clamp(self.x_ + (random.random() - .5) * 900, self.min_x + SIDE, self.max_x - SIDE)
                self.running = abs(self.target - self.x_) > 300
                self.walking = abs(self.target - self.x_) > 40
            elif self.wander and self.prefs.enabled["Auto dances"] and r > .83:
                self.perform(random.choice(tuple(MOVES)[1:]))
            elif r < .72:
                self.chat()
        hop, tilt, sq = 0.0, math.sin(t * 1.1) * 1.3, math.sin(t * 2.4) * .009
        if self.walking and not air and not self.dragging:
            d = self.target - self.x_; self.face_to = 1 if d > 0 else -1
            self.x_ += math.copysign(min(abs(d), (240 if self.running else 105) * dt), d); self.place()
            if abs(d) < 1:
                self.walking = False; self.think_at = t + 3 + random.random() * 5
        if self.dragging and self.moved:
            tilt, sq = clamp(self.last_dx * .025, -16, 16) + math.sin(t * 9) * 2, .03
        if self.land < 1.6:
            self.land += dt; sq -= .16 * math.exp(-self.land * 7) * math.cos(self.land * 22)
        if self.asleep:
            tilt, sq = 5 + math.sin(t * .9), math.sin(t * 1.4) * .016
        self.sy, self.sx = 1 + sq, 1 - sq * .7
        self.angle += (tilt - self.angle) * min(1, dt * 14)
        sink = 0 if self.dragging or air else math.sin(math.radians(abs(self.angle))) * self.pet_w * .4
        self.hop = hop - sink
        f = "open"
        if self.blink_t < 0 and t > self.blink_at:
            self.blink_t = 0.0
        if self.blink_t >= 0:
            self.blink_t += dt; f = "closed" if .05 <= self.blink_t < .13 else "half"
            if self.blink_t > .19:
                self.blink_t, f = -1.0, "open"
                self.blink_at = t + (.15 if random.random() < .2 else 2 + random.random() * 4)
        if self.dragging and self.moved:
            f = "open"
        if t < self.happy_until:
            f = "happy"
        if self.asleep:
            f = "closed"
            if t > self.z_at:
                self.z_at = t + 1.3
                self.emit("z", random.randint(15, 23), SIDE + self.pet_w * .72, TOP + self.pet_h * .05, 12, -30)
        self.face = f
        if self.bubble and t > self.bubble_until:
            self.bubble = ""
        for b in self.bits:
            b[2] += b[4] * dt; b[3] += b[5] * dt; b[6] -= dt
        self.bits = [b for b in self.bits if b[6] > 0]

    def tick(self):
        now = time.monotonic(); dt = min(now - self.clock, .05); self.clock = now
        if not self.manual and self.prefs.enabled["Auto naps"] and now > self.idle_at:
            self.idle_at = now + 1; idle = 0 if self.music else self.desk.idle()
            if idle is not None:
                if idle > NAP_AFTER and not self.asleep:
                    self.asleep, self.walking = True, False
                elif idle <= NAP_AFTER and self.asleep:
                    self.asleep = False; self.prefs.speak("Wake", 2.5)
        if self.dragging and self.native_drag:
            self.move_drag(self.pointer(self.grab_at))
        self.step(dt)
        interval = .10 if self.asleep else 0
        if self.t - self.draw_at >= interval:
            self.render_model(self.t - self.draw_at)
            self.update()
        self.let_clicks_through()

    def bubble_font(self):
        f = QFont(self.font()); f.setPixelSize(14)
        return f

    def bubble_rect(self):
        """Centred over him, but never off the edge of the screen."""
        most = self.width() - SIDE - 32
        b = QFontMetricsF(self.bubble_font()).boundingRect(QRectF(0, 0, most, 400), Qt.AlignCenter | Qt.TextWordWrap | Qt.TextWrapAnywhere, self.bubble)
        w, h = math.ceil(b.width()) + 24, math.ceil(b.height()) + 11
        lo, hi = max(1, self.area.left() - self.x_), min(self.width() - 1, self.area.right() - self.x_) - w
        return QRectF(max(lo, min(hi, (self.width() - w) / 2)), max(1, TOP - h - 22), w, h)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setCompositionMode(QPainter.CompositionMode_Source); p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.save(); ox = .56 * self.pet_w
        p.translate(SIDE + ox, TOP - self.hop + self.pet_h); p.rotate(self.angle)
        p.scale(self.sx, self.sy); p.drawImage(QRectF(-ox, -self.pet_h, self.pet_w, self.pet_h), self.frame); p.restore()
        ink = QColor(35, 38, 42)
        for kind, size, x, y, _vx, _vy, life in self.bits:
            p.setOpacity(clamp(life, 0, 1))
            if kind in ("z", "★"):
                f = QFont(self.font()); f.setPixelSize(size); f.setBold(True); p.setFont(f)
                p.setPen(QColor(120, 150, 215) if kind == "z" else QColor(255, 185, 22))
                p.drawText(QPointF(x, y + size), kind)
            else:
                h = QPainterPath(QPointF(.5, .95))
                h.cubicTo(-.35, .35, .15, -.2, .5, .25); h.cubicTo(.85, -.2, 1.35, .35, .5, .95)
                p.save(); p.translate(x, y); p.scale(size, size); p.fillPath(h, QColor(214, 30, 62)); p.restore()
        p.setOpacity(1)
        if self.bubble:
            p.setFont(self.bubble_font()); r = self.bubble_rect()
            p.setPen(QPen(ink, 1.5)); p.setBrush(Qt.white); p.drawRoundedRect(r, 12, 12)
            p.drawText(r.adjusted(11, 0, -11, 0), Qt.AlignCenter | Qt.TextWordWrap | Qt.TextWrapAnywhere, self.bubble)


def selftest(app, shots):
    """Checks used by the build. Prints one line per check; exit code 1 if any fail."""
    fails = []

    def check(name, ok, info=""):
        print(f"{'PASS' if ok else 'FAIL'}: {name} {info}".rstrip(), flush=True)
        if not ok:
            fails.append(name)

    def pump(secs):
        end = time.monotonic() + secs
        while time.monotonic() < end:
            app.processEvents(); time.sleep(.005)

    pet = Pet(live=False); pet.think_at = 1e9; pet.wander = False; pet.show(); pump(.5)
    def run(secs):
        for _ in range(int(secs * 60)):
            pet.step(1 / 60)
        pet.render_model(secs)
    snap = lambda n: shots and pet.grab().save(os.path.join(shots, n + ".png"))

    def mouse(kind, pos, buttons=Qt.LeftButton):
        app.sendEvent(pet, QMouseEvent(kind, QPointF(pos), QPointF(pet.mapToGlobal(pos)), Qt.LeftButton, buttons, Qt.NoModifier))

    body = QPointF(SIDE + .50 * pet.pet_w, TOP + .21 * pet.pet_h).toPoint(); corner = QPointF(4, 4).toPoint()
    print("platform", app.platformName(), "scale", pet.devicePixelRatioF(), "area", pet.area.getRect())
    real_area = pet.area
    pet.y_ = real_area.bottom() + 720
    pet.perch = pet.y_ + pet.height()
    pet.fit_display()
    check("undocking keeps pet visible", pet.y_ + pet.height() == pet.area.bottom())
    pet.perch = None
    run(1); snap("1_idle"); img = pet.grab().toImage(); r = img.devicePixelRatio()
    check("corner is see-through", img.pixelColor(2, 2).alpha() == 0)
    check("he is drawn", img.pixelColor(int(body.x() * r), int(body.y() * r)).alpha() > 200)
    check("hit test", pet.solid(body) and not pet.solid(corner))
    choices = pet.menu.actions()[1].menu().actions()
    for index, color in reversed(list(enumerate(CHARACTERS))):
        choices[index].trigger(); snap(color)
        check(color + " model", pet.color == color and pet.solid(body))
        for index, clip in enumerate(MOVES):
            pet.menu.actions()[2].menu().actions()[index].trigger()
            run(.4); before = pet.frame.copy(); run(.45)
            check(color + " animation " + str(clip), pet.clip == clip and pet.frame != before)
            snap(color + str(clip))
    pet.action_until = 0
    pet.prefs.enabled["Dance to music"] = pet.playing = pet.walking = True
    run(.2)
    seen = []
    for _ in DANCES:
        seen.append(pet.clip)
        pet.next_dance = pet.t
        run(.05)
    check("music cycles all dances without repeating", sorted(seen) == list(range(9, 9 + len(DANCES)))
          and pet.clip != seen[-1] and not pet.walking)
    pet.perform(2); run(.2)
    check("manual wave overrides playback", pet.clip == 2)
    pet.action_until = 0
    pet.prefs.enabled["Dance to music"] = False; run(.2)
    check("music toggle stops dance", pet.clip == 0)
    pet.playing = False
    mouse(QEvent.MouseButtonPress, body); mouse(QEvent.MouseButtonRelease, body, Qt.NoButton); run(.3); snap("2_poke")
    check("click pokes him", pet.face == "happy" and len(pet.bits) == 6 and bool(pet.bubble)); run(3)
    check("bubble and hearts clear", not pet.bubble and not pet.bits)
    pet.prefs.lines["Click"] = ["test phrase"]
    pet.prefs.enabled["Hearts"] = False
    pet.poke()
    check("custom phrase without hearts", pet.bubble == "test phrase" and not pet.bits)
    run(4)
    pet.prefs.enabled["Click"] = False
    pet.poke()
    check("muted click", not pet.bubble)
    pet.prefs.lines["Click"] = POKES
    pet.prefs.enabled["Click"] = pet.prefs.enabled["Hearts"] = True
    run(4)
    x0 = pet.x_; pet.target, pet.walking = x0 + 200, True; run(1.2); snap("3_walk"); run(4)
    check("walks and stops", abs(pet.x_ - x0 - 200) < 1.5 and not pet.walking); pet.think_at = 1e9
    y0 = pet.y_; mouse(QEvent.MouseButtonPress, body)
    for i in range(1, 11):
        mouse(QEvent.MouseMove, body - QPointF(0, 30).toPoint())
    lifted = y0 - pet.y_; mouse(QEvent.MouseButtonRelease, body, Qt.NoButton)
    check("drag lifts him", lifted > 100, f"({lifted:.0f}px)")
    if LINUX:
        pet.set_wander(True); pet.wander = False
    run(5)
    check("falls back to the floor", pet.y_ == pet.floor and pet.vy == 0)
    if LINUX:
        mouse(QEvent.MouseButtonPress, body)
        mouse(QEvent.MouseMove, body - QPointF(0, 140).toPoint())
        pet.last_move -= .2
        mouse(QEvent.MouseButtonRelease, body, Qt.NoButton)
        run(2)
        check("gentle drag stays placed", abs(pet.y_ - (y0 - 140)) < 2 and not pet.wander)
        pet.set_wander(True); pet.wander = False
    # A taller display to the left, offset above the laptop.
    mouse(QEvent.MouseButtonPress, body)
    left = QRectF(real_area.left() - 1200, real_area.top() - 720, 1200, 1920)
    pet.displays = [real_area, left]
    dest = left.topLeft() + QPointF(350, 350)
    pet.move_drag(dest)
    check("drag across monitors", pet.area == left and pet.x_ == dest.x() - body.x())
    pet.last_move -= .2
    mouse(QEvent.MouseButtonRelease, body, Qt.NoButton)
    pet.set_wander(True); pet.wander = False
    pet.vx = pet.vy = 0; run(4)
    check("lands on destination monitor", pet.y_ == left.bottom() - pet.height())
    pet.x_, pet.y_, pet.vx = pet.max_x, real_area.top(), 1000
    run(.25)
    check("throw back across monitor seam", pet.area == real_area)
    pet.displays = [real_area]; pet.screen_area = real_area
    pet.x_, pet.y_ = pet.max_x - 5, pet.floor
    pet.last_dx, pet.last_dy = 3000, 0
    pet.launch(0); pet.step(.016)
    check("floor flick rebounds from wall", pet.vx < 0 and pet.vy < 0 and len(pet.bits) >= 5)
    run(.12); snap("tumble")
    pet.y_, pet.vy = pet.area.top() - TOP + 1, -2200
    pet.step(.016)
    check("ceiling rebounds", pet.vy > 0 and pet.y_ >= pet.area.top() - TOP)
    run(5)
    check("bounces settle", pet.y_ == pet.floor and pet.vx == pet.vy == 0)
    pet.y_, pet.vx = pet.floor - 300, -9000; run(4); check("hard throw stays on screen", pet.min_x <= pet.x_ <= pet.max_x)
    pump(.3); check("window really is where he is", abs(pet.pos().x() - pet.x_) <= 1 and abs(pet.pos().y() - pet.y_) <= 1, str(pet.pos().toTuple()))
    pet.a_nap.trigger(); run(3); snap("4_sleep"); check("nap", pet.asleep and pet.face == "closed"); pet.a_nap.trigger(); run(2)
    for h in SIZES.values():
        pet.resize_pet(h); run(.3); check(f"size {h} on floor", pet.y_ + pet.height() == pet.area.bottom())
    for h in SIZES.values():  # every line fits, in the middle and at both edges of the screen
        pet.resize_pet(h); bad = set()
        for q in IDLE:
            for x in (pet.min_x, pet.area.center().x(), pet.max_x):
                pet.x_ = x; pet.place(); pet.say(q, 1); b = pet.bubble_rect().translated(pet.x_, 0)
                if b.left() < pet.area.left() or b.right() > pet.area.right() or b.bottom() > TOP + 1:
                    bad.add(q)
        check(f"size {h}: all {len(IDLE)} lines fit", bool(IDLE) and not bad, str(bad or ""))
        pet.x_ = pet.area.center().x(); pet.place(); pet.say("need money for porsche", 1); snap(f"5_line_{h}"); run(2)
    check("version compare", newer("1.10.0", "1.9.9") and not any(newer(a, "1.3.0") for a in ("1.3.0", "1.2.0", None, "junk")))
    check("update source", LATEST == "https://github.com/dexedrne/retardio-desktop-pet/releases/latest")
    pet.offer_update(); check("no update item when up to date", not pet.a_update.isVisible())
    pet.resize_pet(230); pet.asleep, pet.update_to = True, "9.9.9"; run(1); check("update message waits while asleep", not pet.told)
    pet.asleep = False; run(1); snap("6_update"); check("update message", pet.told and "new version" in pet.bubble)
    pet.offer_update(); check("update item in the menu", pet.a_update.isVisible() and "9.9.9" in pet.a_update.text())
    pet.update_to = None; pet.think_at = 1e9; run(13); tops = [pet.desk.on_top(pet)]
    for _ in range(2):
        pet.a_top.trigger(); pump(.3); tops.append(pet.desk.on_top(pet))
    check("always-on-top toggle", pet.isVisible() and tops in ([True, False, True], [None] * 3), str(tops))
    idle = pet.desk.idle(); print("idle seconds:", idle)
    if MAC:
        check("idle time readable", idle is not None and idle >= 0)
        for want in (True, False):
            pet.desk.mac_ignore(pet, want); check(f"click-through set to {want}", pet.desk.mac_ignoring(pet) is want)
    if LINUX:
        check("idle time readable", idle is not None or os.environ.get("XDG_SESSION_TYPE") == "wayland")
        pet.face_to = 1; pet.x_ = pet.area.center().x(); pet.place(); pet.let_clicks_through(); pump(.3)
        if shutil.which("xdotool"):  # real clicks through the X server, with another window behind him
            hits = []; behind = QWidget(); behind.mousePressEvent = lambda e: hits.append(1)
            behind.setGeometry(pet.x() - 40, pet.y() - 40, pet.width() + 80, pet.height()); behind.show(); pump(.5)
            for where, want in ((corner, False), (body, True)):
                had_focus = behind.isActiveWindow()
                pet.happy_until = 0; hits.clear(); g = pet.mapToGlobal(where)
                subprocess.run(["xdotool", "mousemove", str(g.x()), str(g.y()), "click", "1"], check=True, env=outside_env()); pump(.4)
                check("real click pokes him" if want else "real click beside him reaches the window behind",
                      (pet.happy_until > 0) is want and bool(hits) is not want)
                if want and had_focus:
                    check("click preserves keyboard focus", behind.isActiveWindow())
    n0, pet.clock = pet.t, time.monotonic(); pet.timer.start(16); pump(2)
    check("runs live", pet.t - n0 > 1.5, f"({pet.t - n0:.2f}s in 2s)")
    print("ALL PASSED" if not fails else "FAILED: " + ", ".join(fails), flush=True)
    return bool(fails)


def main():
    app = QApplication(sys.argv); app.setApplicationName("Retardio"); app.setQuitOnLastWindowClosed(False)
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest"); return selftest(app, sys.argv[i + 1] if len(sys.argv) > i + 1 else None)
    user = os.getuid() if hasattr(os, "getuid") else "me"
    lock = QLockFile(os.path.join(tempfile.gettempdir(), f"retardio-pet-{user}.lock")); lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        return 0  # he's already out
    pet = Pet(); pet.show(); pet.prefs.speak("Startup", 3)
    threading.Thread(target=pet.watch, daemon=True).start()
    threading.Thread(target=playback.watch, args=(pet, outside_env()), daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
