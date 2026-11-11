"""No native audio in tests: fake module/load sentinels detect forbidden effects."""
import os
from pathlib import Path
import subprocess
import sys

import pytest


def child(tmp_path,code):
    env=os.environ.copy();env['PYTHONDONTWRITEBYTECODE']='1'
    return subprocess.run([sys.executable,'-B','-c',code],env=env,capture_output=True,text=True,timeout=15)


def test_optional_import_cannot_execute_fake_portaudio_initialization(tmp_path):
    fake=tmp_path/'sounddevice.py';marker=tmp_path/'native-called'
    fake.write_text(f"from pathlib import Path\nPath({str(marker)!r}).write_text('fake Pa_Initialize called')\n")
    result=child(tmp_path,f"""
import sys
sys.path.insert(0,{str(tmp_path)!r})
from experiments.magc.live.runner import run_session
try: import sounddevice
except ImportError: pass
""")
    assert result.returncode==0,result.stderr
    assert not marker.exists(),'import-time audio initialization was executed'


def test_preloaded_audio_state_rejects_before_recording(tmp_path):
    folder=tmp_path/'run'
    result=child(tmp_path,f"""
import sys,types
from experiments.magc.live.runner import run_session
sys.modules['sounddevice']=types.ModuleType('sounddevice')
try: run_session({str(folder)!r},duration=.01)
except RuntimeError as e:
    assert 'NO_AUDIO' in str(e)
    print('PRELOADED_REJECTED')
else: raise AssertionError('accepted preloaded audio state')
""")
    assert result.returncode==0,result.stderr
    assert 'PRELOADED_REJECTED' in result.stdout
    assert not folder.exists()


@pytest.mark.parametrize('name',['libportaudio64bit.dll','libfluidsynth-3.dll'])
def test_native_load_audit_rejects_before_native_call(tmp_path,name):
    result=child(tmp_path,f"""
import sys
from experiments.magc.live.runner import run_session
try: sys.audit('ctypes.dlopen',{name!r})
except RuntimeError: print('LOAD_REJECTED')
else: raise AssertionError('native-load audit accepted audio')
""")
    assert result.returncode==0,result.stderr
    assert 'LOAD_REJECTED' in result.stdout


def test_cffi_load_guard_blocks_fake_native_effect(tmp_path):
    marker=tmp_path/'ffi-native-called'
    result=child(tmp_path,f"""
import sys,types
from pathlib import Path
class FakeFFI:
    def dlopen(self,name,*args,**kwargs):
        Path({str(marker)!r}).write_text('fake native init')
sys.modules['cffi']=types.SimpleNamespace(FFI=FakeFFI)
from experiments.magc.live.runner import run_session
try: FakeFFI().dlopen('libportaudio64bit.dll')
except RuntimeError: print('CFFI_REJECTED')
else: raise AssertionError('cffi executed fake native effect')
""")
    assert result.returncode==0,result.stderr
    assert not marker.exists()


@pytest.mark.parametrize('probe',['preloaded_native','failed_scan'])
def test_failed_no_audio_preflight_creates_no_dataset(tmp_path,monkeypatch,probe):
    from experiments.magc.live import no_audio
    from experiments.magc.live.runner import run_session
    if probe=='preloaded_native':monkeypatch.setattr(no_audio,'_loaded_native_audio',lambda:['libportaudio64bit.dll'])
    else:
        def failure():raise no_audio.NoAudioIsolationError('NO_AUDIO_NATIVE_PREFLIGHT_FAILED')
        monkeypatch.setattr(no_audio,'_loaded_native_audio',failure)
    with pytest.raises(no_audio.NoAudioIsolationError):run_session(tmp_path/'run',duration=.01)
    assert not (tmp_path/'run').exists()


def test_guarded_real_dependency_import_has_optional_audio_disabled(tmp_path):
    # Import libraries only: never create HandLandmarker, camera or audio resources.
    result=child(tmp_path,"""
from experiments.magc.live.no_audio import install
install()
import sys
import mediapipe
from mediapipe.tasks.python.audio.core import audio_record
assert audio_record.sd is None
assert 'sounddevice' not in sys.modules and 'fluidsynth' not in sys.modules
print('OPTIONAL_AUDIO_DISABLED_WITHOUT_INITIALIZATION')
""")
    assert result.returncode==0,result.stderr
    assert 'OPTIONAL_AUDIO_DISABLED_WITHOUT_INITIALIZATION' in result.stdout
