"""XM6 v2: cable capture -> OpenAL -> headphones; sensor failures are nonfatal."""
import ctypes as C
import json, logging, math, os, queue, socket, subprocess, sys, threading, time
from pathlib import Path
import tkinter as tk
from tkinter import ttk
import numpy as np
import sounddevice as sd
ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'logs'
TRACKER = ROOT / 'tools/sony-head-tracker.exe'
DLL = ROOT / 'tools/soft_oal.dll'
RATE, BLOCK = 48000, 480
RECENTER_INTERVAL, RECENTER_DURATION = 5., 2.
RECENTER_GRACE, CENTER_TOLERANCE = 2., math.radians(3.)
LOGGER = logging.getLogger('xm6v2')
def restart_starved_sources(al, sources, states):
    """Start together initially, but do not strand a single starved source."""
    pending = [src for src, (state, queued) in zip(sources, states)
               if state != 0x1012 and queued >= 2]
    if len(pending) == len(sources):
        al.alSourcePlayv(len(sources), sources)
    else:
        for src in pending:
            al.alSourcePlay(src)
    return len(pending)


class OpenAL:
    def __init__(self):
        self.lib = C.CDLL(str(DLL))
        specs = {
            'alcGetString': (C.c_void_p, [C.c_void_p, C.c_int]),
            'alcOpenDevice': (C.c_void_p, [C.c_char_p]),
            'alcCloseDevice': (C.c_char, [C.c_void_p]),
            'alcCreateContext': (C.c_void_p, [C.c_void_p, C.POINTER(C.c_int)]),
            'alcMakeContextCurrent': (C.c_char, [C.c_void_p]),
            'alcDestroyContext': (None, [C.c_void_p]),
            'alcGetIntegerv': (None, [C.c_void_p, C.c_int, C.c_int, C.POINTER(C.c_int)]),
            'alGenSources': (None, [C.c_int, C.POINTER(C.c_uint)]),
            'alDeleteSources': (None, [C.c_int, C.POINTER(C.c_uint)]),
            'alGenBuffers': (None, [C.c_int, C.POINTER(C.c_uint)]),
            'alDeleteBuffers': (None, [C.c_int, C.POINTER(C.c_uint)]),
            'alSourcef': (None, [C.c_uint, C.c_int, C.c_float]),
            'alSource3f': (None, [C.c_uint, C.c_int, C.c_float, C.c_float, C.c_float]),
            'alSourcei': (None, [C.c_uint, C.c_int, C.c_int]),
            'alSourcePlay': (None, [C.c_uint]),
            'alSourcePlayv': (None, [C.c_int, C.POINTER(C.c_uint)]),
            'alSourceStop': (None, [C.c_uint]),
            'alGetSourcei': (None, [C.c_uint, C.c_int, C.POINTER(C.c_int)]),
            'alSourceQueueBuffers': (None, [C.c_uint, C.c_int, C.POINTER(C.c_uint)]),
            'alSourceUnqueueBuffers': (None, [C.c_uint, C.c_int, C.POINTER(C.c_uint)]),
            'alBufferData': (None, [C.c_uint, C.c_int, C.c_void_p, C.c_int, C.c_int]),
            'alListenerfv': (None, [C.c_int, C.POINTER(C.c_float)]),
            'alGetError': (C.c_int, []),
        }
        for name, (result, args) in specs.items():
            fn = getattr(self.lib, name)
            fn.restype, fn.argtypes = result, args
            setattr(self, name, fn)

    def outputs(self):
        ptr = self.alcGetString(None, 0x1013)
        names, offset = [], 0
        while ptr:
            value = C.string_at(ptr + offset)
            if not value:
                break
            names.append(value.decode('utf-8'))
            offset += len(value) + 1
        return names

    def check(self):
        error = self.alGetError()
        if error:
            raise RuntimeError(f'Spatial renderer error: 0x{error:x}')


def orientation(q):
    """Convert tracker's X-right/Y-forward/Z-up to OpenAL X-right/Y-up/Z-back."""
    q = np.asarray(q, dtype=float)
    q = q / np.linalg.norm(q)
    w, x, forward, up = q
    y, z = up, -forward
    matrix = np.array([[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
                       [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                       [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]])
    return np.concatenate((-matrix[:, 2], matrix[:, 1]))


def relative_quaternion(reference, current):
    a, b, c, d = np.asarray(reference) * [1, -1, -1, -1]
    w, x, y, z = current
    return [a*w-b*x-c*y-d*z, a*x+b*w+c*z-d*y,
            a*y-b*z+c*w+d*x, a*z+b*y-c*x+d*w]


def speaker_position(azimuth, elevation):
    az, el = math.radians(azimuth), math.radians(elevation)
    return math.sin(az)*math.cos(el), math.sin(el), -math.cos(az)*math.cos(el)


def blend_quaternion(start, target, amount):
    """Interpolate rotations along the shortest arc, including across +/-180°."""
    start, target = np.asarray(start, dtype=float), np.asarray(target, dtype=float)
    dot = float(start @ target)
    if dot < 0:
        target, dot = -target, -dot
    if dot > .9995:
        result = start + amount * (target - start)
    else:
        angle = math.acos(np.clip(dot, -1., 1.))
        result = (math.sin((1-amount)*angle)*start + math.sin(amount*angle)*target) / math.sin(angle)
    return (result / np.linalg.norm(result)).tolist()


class Equalizer:
    """Complementary gentle tone bands; persistent stereo filter state."""
    def __init__(self):
        self.state = [0., 0., 0., 0.]
        self.gains = np.ones(3)

    def process(self, data, settings):
        bass, mid, treble, preamp = settings
        target = 10. ** ((np.array([bass, mid, treble]) + preamp) / 20.)
        # Ramp gain changes across the block to avoid abrupt level steps.
        gains = np.linspace(self.gains, target, len(data))
        self.gains = target
        a = 1. - math.exp(-2. * math.pi * 200. / RATE)
        b = 1. - math.exp(-2. * math.pi * 4000. / RATE)
        l0, l1, h0, h1 = self.state
        low, upper = np.empty_like(data), np.empty_like(data)
        for i, (left, right) in enumerate(data):
            l0 += a * (float(left) - l0)
            l1 += a * (float(right) - l1)
            h0 += b * (float(left) - h0)
            h1 += b * (float(right) - h1)
            low[i] = l0, l1
            upper[i] = h0, h1
        self.state = [l0, l1, h0, h1]
        # This form preserves the original samples exactly at flat settings.
        return (data + low * (gains[:, 0:1]-1.)
                + (upper-low) * (gains[:, 1:2]-1.)
                + (data-upper) * (gains[:, 2:3]-1.)).astype(np.float32)


class Engine:
    def __init__(self):
        self.stop = threading.Event()
        self.ready = threading.Event()
        self.error = None
        self.audio = queue.Queue(maxsize=8)
        self.quaternion = [1., 0., 0., 0.]
        self.reference = [1., 0., 0., 0.]
        self.reference_lock = threading.Lock()
        self.off_center_since = None
        self.recenter_transition = None
        self.sample_time = 0.
        self.level = 0.
        self.width = 35.
        self.elevation = 0.
        self.eq = Equalizer()
        self.eq_settings = (0., 0., 0., 0.)
        self.gain = .75
        self.reverse = True
        self.spatial_mix = 1.
        self.low_state = np.zeros(2, dtype=np.float32)
        self.dropouts = 0
        self.restarts = 0
        self.capture_time = 0.
        self.signal_time = 0.
        self.invalid_samples = 0
        self.render_peak = 0.
        self.tracker = None
        self.sock = None

    def recenter(self):
        with self.reference_lock:
            self.reference = list(self.quaternion)
            self.recenter_transition = None
            self.off_center_since = None

    def update_reference(self, now):
        with self.reference_lock:
            if self.recenter_transition is None:
                dot = abs(float(np.asarray(self.reference) @ self.quaternion))
                angle = 2 * math.acos(np.clip(dot, 0., 1.))
                if angle <= CENTER_TOLERANCE:
                    self.off_center_since = None
                elif self.off_center_since is None:
                    self.off_center_since = now
                elif now - self.off_center_since >= RECENTER_GRACE + RECENTER_INTERVAL:
                    self.recenter_transition = (now, list(self.reference), list(self.quaternion))
                    self.off_center_since = None
            if self.recenter_transition is not None:
                started, origin, target = self.recenter_transition
                progress = min(1., max(0., (now-started) / RECENTER_DURATION))
                # Slow start, later acceleration, then settle with zero end velocity.
                eased = progress**3 * (4 - 3*progress)
                self.reference = blend_quaternion(origin, target, eased)
                if progress >= 1:
                    self.recenter_transition = None
            return list(self.reference)

    def tracking(self):
        while not self.stop.is_set():
            try:
                data, _ = self.sock.recvfrom(8192)
                sample = json.loads(data)
                q = np.asarray(sample['quaternion'], dtype=float)
                norm = np.linalg.norm(q)
                if q.shape == (4,) and np.isfinite(q).all() and norm > .1:
                    self.quaternion = (q / norm).tolist()
                    self.sample_time = time.monotonic()
            except socket.timeout:
                continue
            except (ValueError, KeyError):
                continue
            except OSError:
                break

    def capture(self, data, frames, timing, status):
        self.capture_time = time.monotonic()
        if status:
            self.dropouts += 1
        if not np.isfinite(data).all():
            self.invalid_samples += 1
            LOGGER.warning('Discarding non-finite input samples (block %d)', self.invalid_samples)
            data = np.nan_to_num(data, nan=0., posinf=0., neginf=0.)
        self.level = float(np.max(np.abs(data)))
        if self.level > .0001:
            self.signal_time = self.capture_time
        try:
            self.audio.put_nowait(data.copy())
        except queue.Full:
            self.dropouts += 1
            # Discard stale input rather than accumulating perceptible delay.
            try:
                self.audio.get_nowait()
                self.audio.put_nowait(data.copy())
            except (queue.Empty, queue.Full):
                pass

    def split_bass(self, data):
        # Complementary one-pole split. Preserve low bass in unspatialized stereo.
        alpha = 1. - math.exp(-2. * math.pi * 180. / RATE)
        low = np.empty_like(data)
        state = self.low_state
        if not np.isfinite(state).all():
            LOGGER.warning('Resetting non-finite bass filter state')
            state.fill(0)
        for i, frame in enumerate(data):
            state += alpha * (frame - state)
            low[i] = state
        return low, data - low

    def run(self, output):
        log = None
        try:
            LOGGER.info('Audio engine starting')
            try:
                self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.sock.bind(('127.0.0.1', 45433))
                self.sock.settimeout(.2)
                DATA.mkdir(parents=True, exist_ok=True)
                log = open(DATA / ('tracker-' + time.strftime('%Y%m%d-%H%M%S') + '.log'), 'w')
                self.tracker = subprocess.Popen([str(TRACKER), 'bridge', '--port', '45432', '--smoothing', '1'],
                    stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
                threading.Thread(target=self.tracking, daemon=True).start()
            except Exception:
                LOGGER.exception("Sensor startup failed; continuing audio without tracking")
            while not self.stop.is_set():
                self.ready.clear()
                self.audio = queue.Queue(maxsize=8)
                self.low_state.fill(0)
                self.capture_time = 0.
                self.render(output)
        except Exception as exc:
            LOGGER.exception('Audio engine failed')
            self.error = str(exc)
        finally:
            self.stop.set()
            if self.tracker:
                self.tracker.terminate()
                try:
                    self.tracker.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.tracker.kill()
                    self.tracker.wait()
            if self.sock:
                self.sock.close()
            if log:
                log.close()
            LOGGER.info('Audio engine stopped')

    def render(self, output):
        """Capture cable audio and render to the explicitly selected headphones."""
        al, device, context, sources, buffers = None, None, None, None, None
        try:
            al = OpenAL()
            device = al.alcOpenDevice(output.encode('utf-8'))
            if not device:
                raise RuntimeError('Cannot open the selected headphone output.')
            attrs = (C.c_int * 9)(0x1007, RATE, 0x1008, 100, 0x1992, 1, 0x19AC, 0x19B2, 0)
            context = al.alcCreateContext(device, attrs)
            if not context or not al.alcMakeContextCurrent(context):
                raise RuntimeError('Cannot create the spatial audio renderer.')
            hrtf = C.c_int()
            al.alcGetIntegerv(device, 0x1993, 1, C.byref(hrtf))
            if hrtf.value not in (1, 2):
                raise RuntimeError(f'HRTF rendering was not enabled (status {hrtf.value}).')
            sources = (C.c_uint * 3)()
            buffers = (C.c_uint * 18)()
            al.alGenSources(3, sources)
            al.alGenBuffers(18, buffers)
            free = [list(buffers[i*6:i*6+6]) for i in range(3)]
            for src in sources:
                al.alSourcef(src, 0x1021, 0.)  # No distance attenuation.
                al.alSourcei(src, 0x1214, 1)  # Always spatialize mono speakers.
            al.alSourcei(sources[2], 0x1214, 0)  # Stereo bass / direct comparison.
            # Non-spatialized stereo otherwise still passes through OpenAL's
            # virtual-speaker decoder. Route these channels to L/R directly.
            al.alSourcei(sources[2], 0x1033, 1)  # AL_DIRECT_CHANNELS_SOFT
            inputs = [(i, d) for i, d in enumerate(sd.query_devices())
                      if 'CABLE Output' in d['name'] and d['max_input_channels'] >= 2
                      and sd.query_hostapis(d['hostapi'])['name'] == 'Windows WASAPI']
            if not inputs:
                raise RuntimeError('VB-CABLE capture endpoint not found.')
            with sd.InputStream(device=inputs[0][0], channels=2, samplerate=RATE,
                                blocksize=BLOCK, dtype='float32', latency=.03,
                                callback=self.capture) as capture_stream:
                al.check()
                self.ready.set()
                LOGGER.info('Audio renderer ready; existing tracker connection retained')
                started = time.monotonic()
                last_health = started
                while not self.stop.is_set():
                    now = time.monotonic()
                    if not capture_stream.active or now - (self.capture_time or started) > 3:
                        raise RuntimeError('VB-CABLE capture stopped. Stop and start to reconnect.')
                    if now - last_health > 10:
                        LOGGER.info('Audio health: input_peak=%.5f render_peak=%.5f input_queue=%d buffer_warnings=%d starts=%d sensor_age_ms=%.0f',
                            self.level, self.render_peak, self.audio.qsize(), self.dropouts, self.restarts,
                            (now-self.sample_time)*1000)
                        last_health = now
                    connected = C.c_int()
                    al.alcGetIntegerv(device, 0x313, 1, C.byref(connected))
                    if not connected.value:
                        raise RuntimeError('Headphone audio disconnected. Stop and start to reconnect.')
                    relative = relative_quaternion(self.update_reference(now), self.quaternion)
                    if self.reverse:
                        relative = np.asarray(relative) * [1, -1, -1, -1]
                    pose = orientation(relative)
                    al.alListenerfv(0x100F, (C.c_float * 6)(*pose))
                    for side, src in enumerate(sources):
                        if side < 2:
                            angle = self.width * (-1 if side == 0 else 1)
                            al.alSource3f(src, 0x1004, *speaker_position(angle, self.elevation))
                        al.alSourcef(src, 0x100A, self.gain * (.95 * self.spatial_mix if side < 2 else 1.))
                        done = C.c_int()
                        al.alGetSourcei(src, 0x1016, C.byref(done))
                        for _ in range(done.value):
                            buf = C.c_uint()
                            al.alSourceUnqueueBuffers(src, 1, C.byref(buf))
                            free[side].append(buf.value)
                    if all(free):
                        try:
                            data = self.audio.get(timeout=.003)
                        except queue.Empty:
                            continue
                        data = self.eq.process(data, self.eq_settings)
                        low, high = self.split_bass(data)
                        direct = data if self.spatial_mix == 0 else low + high * (1. - self.spatial_mix)
                        signals = [high[:, 0], high[:, 1], direct]
                        self.render_peak = max(float(np.max(np.abs(signal))) for signal in signals)
                        for side, src in enumerate(sources):
                            pcm = np.ascontiguousarray(signals[side], dtype=np.float32)
                            buf = C.c_uint(free[side].pop())
                            al.alBufferData(buf, 0x10010 if side < 2 else 0x10011, pcm.ctypes.data, pcm.nbytes, RATE)
                            al.alSourceQueueBuffers(src, 1, C.byref(buf))
                        states = []
                        for src in sources:
                            state, queued = C.c_int(), C.c_int()
                            al.alGetSourcei(src, 0x1010, C.byref(state))
                            al.alGetSourcei(src, 0x1015, C.byref(queued))
                            states.append((state.value, queued.value))
                        resumed = restart_starved_sources(al, sources, states)
                        if resumed:
                            self.restarts += resumed
                            LOGGER.info('Started/resumed %d audio sources; states=%s', resumed, states)
                    else:
                        self.stop.wait(.002)
                    al.check()
        finally:
            if sources is not None and context:
                for src in sources:
                    al.alSourceStop(src)
                al.alDeleteSources(3, sources)
            if buffers is not None and context:
                al.alDeleteBuffers(18, buffers)
            if context:
                al.alcMakeContextCurrent(None)
                al.alcDestroyContext(context)
            if device:
                al.alcCloseDevice(device)


class App:
    def __init__(self, root):
        self.root, self.engine, self.worker = root, None, None
        root.title('XM6 Tracker v2')
        root.resizable(False, False)
        panel = ttk.Frame(root, padding=20)
        panel.pack(fill='both', expand=True)
        ttk.Label(panel, text='XM6 Tracker', font=('Segoe UI', 20)).pack(anchor='w')
        ttk.Label(panel, text='Route your music app to CABLE Input in Windows Volume mixer.').pack(pady=(8,16))
        ttk.Label(panel, text='Headphone output').pack(anchor='w')
        outputs = [n for n in OpenAL().outputs() if 'CABLE' not in n]
        self.output = ttk.Combobox(panel, values=outputs, state='readonly', width=65)
        self.output.pack(fill='x')
        self.output.set(next((n for n in outputs if 'XM6' in n), outputs[0] if outputs else ''))
        self.spatial = tk.BooleanVar(value=True)
        ttk.Checkbutton(panel, text='Spatial audio', variable=self.spatial).pack(anchor='w', pady=12)
        self.width = tk.DoubleVar(value=35)
        self.height = tk.DoubleVar(value=0)
        self.volume = tk.DoubleVar(value=75)
        self.add_slider(panel, 'Speaker angle', self.width, 15, 75, lambda v: f'{v:.0f}°')
        self.add_slider(panel, 'Speaker height · 0° = ear level', self.height, -45, 45, lambda v: f'{v:+.0f}°')
        self.add_slider(panel, 'Output volume', self.volume, 0, 100, lambda v: f'{v:.0f}%')
        self.eq_bass = tk.DoubleVar(value=0)
        self.eq_mid = tk.DoubleVar(value=0)
        self.eq_treble = tk.DoubleVar(value=0)
        self.eq_preamp = tk.DoubleVar(value=0)
        eq_panel = ttk.LabelFrame(panel, text='Equalizer', padding=8)
        eq_panel.pack(fill='x', pady=(12, 0))
        for title, var in [('Bass · below 200 Hz', self.eq_bass), ('Mid · 200 Hz–4 kHz', self.eq_mid), ('Treble · above 4 kHz', self.eq_treble)]:
            self.add_slider(eq_panel, title, var, -12, 12, lambda v: f'{v:+.1f} dB')
        self.add_slider(eq_panel, 'Preamp · lower for boost headroom', self.eq_preamp, -12, 0, lambda v: f'{v:+.1f} dB')
        ttk.Button(eq_panel, text='Reset EQ', command=self.reset_eq).pack(anchor='w', pady=(6, 0))
        row = ttk.Frame(panel)
        row.pack(fill='x', pady=15)
        self.button = ttk.Button(row, text='Start', command=self.toggle)
        self.button.pack(side='left')
        ttk.Button(row, text='Recenter', command=lambda: self.engine and self.engine.recenter()).pack(side='left', padx=8)
        ttk.Button(row, text='Open logs', command=lambda: os.startfile(DATA)).pack(side='left')
        self.status = tk.StringVar(value='Ready')
        ttk.Label(panel, textvariable=self.status, wraplength=500).pack(anchor='w')
        self.detail = tk.StringVar()
        ttk.Label(panel, textvariable=self.detail, wraplength=500).pack(anchor='w', pady=8)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(200, self.poll)

    def add_slider(self, panel, title, variable, minimum, maximum, format_value):
        row = ttk.Frame(panel)
        row.pack(fill='x', pady=(8, 0))
        ttk.Label(row, text=title).pack(side='left')
        readout = tk.StringVar(value=format_value(variable.get()))
        ttk.Label(row, textvariable=readout).pack(side='right')
        variable.trace_add('write', lambda *_: readout.set(format_value(variable.get())))
        ttk.Scale(panel, from_=minimum, to=maximum, variable=variable).pack(fill='x')

    def reset_eq(self):
        for var in (self.eq_bass, self.eq_mid, self.eq_treble, self.eq_preamp):
            var.set(0)

    def apply_controls(self):
        self.engine.eq_settings = tuple(v.get() for v in (self.eq_bass, self.eq_mid, self.eq_treble, self.eq_preamp))
        self.engine.width = self.width.get()
        self.engine.elevation = self.height.get()
        self.engine.gain = self.volume.get() / 100.
        self.engine.spatial_mix = float(self.spatial.get())

    def toggle(self):
        if self.worker and self.worker.is_alive():
            self.engine.stop.set()
            self.status.set('Stopping…')
            return
        if not self.output.get():
            self.status.set('Choose headphones first.')
            return
        self.engine = Engine()
        self.apply_controls()
        self.worker = threading.Thread(target=self.engine.run, args=(self.output.get(),), daemon=True)
        LOGGER.info('Start requested: output=%s', self.output.get())
        self.worker.start()
        self.button.configure(text='Stop')
        self.output.configure(state='disabled')

    def poll(self):
        if self.engine:
            self.apply_controls()
            age = time.monotonic() - self.engine.sample_time
            if not self.worker.is_alive():
                self.status.set(self.engine.error or 'Stopped')
                self.button.configure(text='Start')
                self.output.configure(state='readonly')
            elif self.engine.stop.is_set():
                self.status.set('Stopping…')
            elif self.engine.ready.is_set():
                self.status.set('Playing · tracking active' if age < 3 else 'Playing · sensor unavailable; holding direction')
            else:
                self.status.set('Starting audio…')
            self.detail.set(f'Input {self.engine.level:.3f} · buffer warnings {self.engine.dropouts} · source starts {self.engine.restarts}')
        self.root.after(200, self.poll)

    def close(self):
        if self.worker and self.worker.is_alive():
            self.engine.stop.set()
            self.status.set('Stopping…')
            self.root.after(100, self.close)
        else:
            self.root.destroy()

if __name__ == '__main__':
    DATA.mkdir(exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S') + '-' + str(os.getpid())
    logging.basicConfig(filename=DATA / ('session-' + stamp + '.log'), level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s', encoding='utf-8')
    LOGGER.info('Launch: script=%s python=%s', __file__, sys.executable)
    import faulthandler
    crash = open(DATA / ('native-' + stamp + '.log'), 'w')
    faulthandler.enable(crash)
    try:
        root = tk.Tk()
        root.report_callback_exception = lambda typ, val, tb: LOGGER.error('UI failure', exc_info=(typ,val,tb))
        App(root)
        root.mainloop()
    except Exception:
        LOGGER.exception('Application failed')
        raise
    finally:
        LOGGER.info('Application closed')
