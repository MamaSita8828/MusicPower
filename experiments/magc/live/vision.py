"""Spawn-only vision owner. All camera/MediaPipe creation is inside the child."""
from .no_audio import install
install()
import time
from threading import Event
from queue import Full
from musicpower.music.hand_control import HandRoleRouter
from musicpower.music.models import HandMode, HandRoles, RoutedHands
from musicpower.vision.motion import MotionEstimator
from musicpower.vision.features import extract_features
from musicpower.gesture.recognizer import recognize_gesture, unknown_prediction
from ..contracts import Observation
from .codec import encode_observation, decode_input


class VisionProcessor:
    def __init__(self,stream_id,epoch):
        self.stream_id=stream_id;self.epoch=epoch;self.router=HandRoleRouter();self.motion=MotionEstimator()

    def process_hands(self,hands,sequence,t,*,now):
        routed=self.router.route(hands,HandMode.ONE_HAND,HandRoles.NORMAL)
        if routed.play is None:
            self.motion.reset();features=None
        else:features=extract_features(routed.play,self.motion.update(routed.play))
        start=now();cpu=time.thread_time_ns()
        prediction=unknown_prediction() if features is None else recognize_gesture(features)
        end=now();available=now()
        return Observation(self.stream_id,self.epoch,sequence,t,available,prediction,routed),{
            'recognizer_start':start,'recognizer_end':end,'available':available,
            'cpu_s':(time.thread_time_ns()-cpu)/1e9}


def worker(source,output,stop,origin,stream_id,model_path=None,camera_index=0,control=None,
           *,camera_factory=None,tracker_factory=None):
    now=lambda:time.monotonic()-origin
    camera=tracker=None;errors=[]
    control=output if control is None else control
    def emit(message):
        try:control.put(message,timeout=.1);return True
        except Full:
            errors.append('CONTROL_BACKPRESSURE');return False
    def stage(phase):emit({'kind':'STAGE','phase':phase,'r':now()})
    def data(message):
        while not stop.is_set():
            try:output.put(message,timeout=.02);return True
            except Full:continue
        return False
    try:
        emit({'kind':'NO_AUDIO','receipt':install()})
        stage('WORKER_STARTED')
        if source in ('simulated','blocked'):
            data({'kind':'READY'})
            for i in range(6):
                if stop.is_set():return
                t=now()
                row={'kind':'observation','stream_id':stream_id,'epoch':0,'sequence':i,'t':t,'r':t,
                     'label':'OPEN_PALM','score':1.,'fingers':['EXTENDED']*4,'palm_y_samples':[.5]*5}
                if not data({'kind':'OBSERVATION','row':row,'meta':{'recognizer_start':t,'recognizer_end':t,'available':t,'cpu_s':0.}}):return
                stop.wait(.04)
            if source=='blocked':
                stage('SIMULATED_NATIVE_BLOCK');Event().wait()
            else:stop.wait()
            return
        if camera_factory is None:
            from musicpower.vision.tracker import LatestFrameCamera
            camera_factory=LatestFrameCamera
        if tracker_factory is None:
            from musicpower.vision.two_hand_tracker import TwoHandTracker
            tracker_factory=TwoHandTracker
        from musicpower.vision.models import InvalidLandmarksError
        stage('CAMERA_CONSTRUCT_ENTER');camera=camera_factory(camera_index);stage('CAMERA_CONSTRUCT_EXIT')
        stage('TRACKER_CREATE_ENTER');tracker=tracker_factory(model_path);stage('TRACKER_CREATE_EXIT')
        processor=VisionProcessor(stream_id,0)
        stage('CAMERA_START_ENTER');camera.start();stage('CAMERA_START_EXIT');last=-1
        data({'kind':'READY'})
        while not stop.is_set():
            stage('FRAME_POLL_ENTER')
            frame=camera.get_latest(last)
            stage('FRAME_POLL_EXIT')
            if frame is None:
                stop.wait(.002);continue
            last=frame.sequence;t=frame.timestamp_s-origin
            stage('INFERENCE_ENTER')
            try:hands=tracker.process_bgr(frame.bgr,t)
            except InvalidLandmarksError:
                hands=();data({'kind':'INVALID_LANDMARKS','sequence':last})
            stage('INFERENCE_EXIT')
            obs,meta=processor.process_hands(hands,last,t,now=now)
            if not data({'kind':'OBSERVATION','row':encode_observation(obs),'meta':meta}):break
    except Exception as cause:
        reason=f'{type(cause).__name__}: {cause}';errors.append(reason)
        emit({'kind':'ERROR','reason':reason,'r':now()})
    finally:
        if stop.is_set():stage('STOP_RECEIVED')
        for name,resource in (('CAMERA',camera),('TRACKER',tracker)):
            if resource is not None:
                stage(name+'_CLOSE_ENTER')
                try:resource.close();stage(name+'_CLOSE_EXIT')
                except Exception as cause:
                    reason=f'VISION_CLOSE:{name}:{type(cause).__name__}: {cause}';errors.append(reason)
                    emit({'kind':'ERROR','reason':reason,'phase':name+'_CLOSE','r':now()})
        # Parent drains both channels while joining, including Queue feeder flush.
        try:emit({'kind':'NO_AUDIO','receipt':install()})
        except Exception as cause:
            reason='NO_AUDIO_FINAL_PREFLIGHT: '+str(cause);errors.append(reason)
            emit({'kind':'ERROR','reason':reason,'r':now()})
        stage('DATA_FLUSH_ENTER')
        if control is not output:
            if hasattr(output,'close'):output.close()
            if hasattr(output,'join_thread'):output.join_thread()
        stage('DATA_FLUSH_EXIT')
        stage('PROCESS_EXIT_PENDING')
        emit({'kind':'DONE','outcome':'WORKER_ERROR' if errors else 'NORMAL_DONE','r':now()})
        if control is not output:
            if hasattr(control,'close'):control.close()
            if hasattr(control,'join_thread'):control.join_thread()
