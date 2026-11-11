"""Versioned camera/runtime/audio evidence, with read-only legacy interpretation."""


def hardware_status(source,shutdown,observation_count,parent_guard):
    phases=set(shutdown['phases_seen'])
    camera_started='CAMERA_START_EXIT' in phases
    normal=shutdown['outcome']=='NORMAL_DONE'
    camera='NOT_RUN' if not camera_started and 'CAMERA_START_ENTER' not in phases else 'PARTIAL'
    if camera_started and observation_count and normal:camera='RUN'
    tracker='RUN' if 'TRACKER_CREATE_EXIT' in phases else 'NOT_RUN'
    cleanup='PASS' if 'CAMERA_CLOSE_EXIT' in phases else 'UNKNOWN'
    if any('VISION_CLOSE:CAMERA:' in e for e in shutdown['errors']):cleanup='FAILED'
    elif shutdown['timeout_phase']=='CAMERA_CLOSE_ENTER':cleanup='TIMEOUT'
    return {'schema':'MAGC_HARDWARE_STATUS_V2','requested_source':source,
            'CAMERA_HARDWARE':{'status':camera if source=='camera' else 'NOT_RUN',
                'initialized':camera_started,'observations':observation_count if source=='camera' else 0,
                'cleanup':cleanup},
            'MEDIAPIPE_RUNTIME':{'status':tracker if source=='camera' else 'NOT_RUN',
                'inference_observed':'INFERENCE_EXIT' in phases},
            'NO_AUDIO_MODE':{'enabled':True,'parent_guard':parent_guard,'worker_guard':shutdown['worker_no_audio'],
                'proof':'PARENT_AND_WORKER_GUARDED' if shutdown['worker_no_audio'] else 'PARENT_GUARDED_CHILD_RECEIPT_UNAVAILABLE'},
            'NATIVE_AUDIO':'NOT_RUN','PHYSICAL_AUDIO_LATENCY':'UNMEASURED'}


def parse_hardware_status(quality):
    """Never rewrite the historical hardware=NOT_RUN literal in an old dataset."""
    if quality.get('quality_schema')=='MAGC_LIVE_QUALITY_V2':
        value=quality['hardware_status']
        if value.get('schema')!='MAGC_HARDWARE_STATUS_V2' or value.get('NATIVE_AUDIO')!='NOT_RUN' or value.get('PHYSICAL_AUDIO_LATENCY')!='UNMEASURED':
            raise ValueError('invalid hardware metadata V2')
        return value
    observed=quality.get('observed_fps') is not None
    return {'schema':'MAGC_HARDWARE_STATUS_LEGACY_INTERPRETATION',
            'CAMERA_HARDWARE':'PARTIAL' if quality.get('source')=='camera' and observed else 'UNKNOWN' if quality.get('source')=='camera' else 'NOT_RUN',
            'MEDIAPIPE_RUNTIME':'OBSERVATIONS_REPORTED' if quality.get('source')=='camera' and observed else 'UNKNOWN',
            'NO_AUDIO_MODE':'LEGACY_UNVERIFIED','NATIVE_AUDIO':'NOT_RUN_REPORTED_UNVERIFIED',
            'PHYSICAL_AUDIO_LATENCY':'UNMEASURED','original_hardware_literal':quality.get('hardware')}
