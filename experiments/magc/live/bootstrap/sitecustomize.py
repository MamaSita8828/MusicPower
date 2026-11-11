"""Explicit no-audio child/test bootstrap. A failed guard must stop Python startup."""
try:
    from experiments.magc.live.no_audio import install
    install()
except BaseException as cause:
    import os
    import sys
    sys.stderr.write('NO_AUDIO_BOOTSTRAP_FAILED: '+str(cause)+'\n')
    sys.stderr.flush()
    os._exit(78)
