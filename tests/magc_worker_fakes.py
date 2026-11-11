"""Spawn-picklable fakes only; no camera, MediaPipe or native audio constructors."""
from threading import Event
from types import SimpleNamespace
import time


class Camera:
    def __init__(self,index):self.sequence=-1
    def start(self):pass
    def get_latest(self,last):
        time.sleep(.01);self.sequence+=1
        return SimpleNamespace(sequence=self.sequence,timestamp_s=time.monotonic(),bgr=None)
    def close(self):pass


class SlowCamera(Camera):
    def close(self):time.sleep(.65)


class ErrorCamera(Camera):
    def close(self):raise RuntimeError('FAKE_CAMERA_CLOSE_ERROR')


class BlockCamera(Camera):
    def close(self):Event().wait()


class Tracker:
    def __init__(self,path):pass
    def process_bgr(self,bgr,t):return ()
    def close(self):pass


class BlockTracker(Tracker):
    def close(self):Event().wait()


class BlockInference(Tracker):
    def process_bgr(self,bgr,t):Event().wait()


def camera_worker(source,output,stop,origin,stream,model,index,control):
    from experiments.magc.live.vision import worker
    worker(source,output,stop,origin,stream,model,index,control,camera_factory=Camera,tracker_factory=Tracker)


def slow_worker(source,output,stop,origin,stream,model,index,control):
    from experiments.magc.live.vision import worker
    worker(source,output,stop,origin,stream,model,index,control,camera_factory=SlowCamera,tracker_factory=Tracker)


def error_worker(source,output,stop,origin,stream,model,index,control):
    from experiments.magc.live.vision import worker
    worker(source,output,stop,origin,stream,model,index,control,camera_factory=ErrorCamera,tracker_factory=Tracker)


def block_camera_worker(source,output,stop,origin,stream,model,index,control):
    from experiments.magc.live.vision import worker
    worker(source,output,stop,origin,stream,model,index,control,camera_factory=BlockCamera,tracker_factory=Tracker)


def block_tracker_worker(source,output,stop,origin,stream,model,index,control):
    from experiments.magc.live.vision import worker
    worker(source,output,stop,origin,stream,model,index,control,camera_factory=Camera,tracker_factory=BlockTracker)


def block_inference_worker(source,output,stop,origin,stream,model,index,control):
    from experiments.magc.live.vision import worker
    worker(source,output,stop,origin,stream,model,index,control,camera_factory=Camera,tracker_factory=BlockInference)


def feeder_worker(source,output,stop,origin,stream,model,index,control):
    from experiments.magc.live.no_audio import install
    control.put({'kind':'NO_AUDIO','receipt':install()});output.put({'kind':'READY'})
    stop.wait()
    # More than queue capacity. Parent must drain concurrently with process join.
    for i in range(400):output.put({'kind':'INVALID_LANDMARKS','sequence':i})
    control.put({'kind':'DONE','outcome':'NORMAL_DONE'})
