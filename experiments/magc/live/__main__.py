from .no_audio import install
install()
import argparse
import json
import sys
from pathlib import Path
from ..policies import Offsets
from ..replay import canonical
from .audio import require_audio_authority
from .runner import run_session
from .calibration_import import import_report


def main():
    parser=argparse.ArgumentParser(description='MAGC experimental local technical no-audio pipeline')
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--policy',choices=list('ABCD'),default='C')
    parser.add_argument('--source',choices=['simulated','blocked','camera'],default='simulated')
    parser.add_argument('--duration',type=float,default=2.)
    parser.add_argument('--model',type=Path)
    parser.add_argument('--camera',type=int,default=0)
    parser.add_argument('--calibration-report',type=Path)
    parser.add_argument('--audio',action='store_true')
    parser.add_argument('--record-video',action='store_true')
    args=parser.parse_args()
    try:
        if args.audio:require_audio_authority()
        if args.record_video:raise ValueError('BLOCKED_RAW_MEDIA: separate owner authorization required')
        offsets=Offsets()
        binding=None
        if args.calibration_report:
            if args.policy!='D':raise ValueError('calibration report requires D')
            offsets,binding=import_report(args.calibration_report)
        result=run_session(args.output,policy=args.policy,source=args.source,duration=args.duration,
                           model_path=args.model,camera_index=args.camera,offsets=offsets,calibration_binding=binding)
    except (ValueError,RuntimeError,OSError,TypeError,KeyError) as cause:
        print(f'EXPERIMENT_REJECTED: {cause}',file=sys.stderr);return 2
    print(canonical(result['quality']).decode(),end='')
    return 0 if result['quality']['recording_complete'] and not result['quality']['worker_error'] else 2


if __name__=='__main__':raise SystemExit(main())
