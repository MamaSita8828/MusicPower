"""Fail-closed no-audio bootstrap, before native-capable dependency imports."""
import ctypes
import os
from pathlib import Path
import sys
import time

BLOCKED=('sounddevice','_sounddevice','_sounddevice_data','fluidsynth','pyfluidsynth',
         'pyaudio','_portaudio','soundcard','pygame.mixer')
_installed=False
_denied=[]
_started=None


class NoAudioIsolationError(RuntimeError):pass


def _audio_library(name):
    name=str(name or '').lower()
    return any(part in name for part in ('portaudio','fluidsynth','libasound','libpulse'))


def native_load(name,loader,*args,**kwargs):
    """Shared ctypes/CFFI barrier; validation precedes the loader's effects."""
    if _audio_library(name):
        _denied.append({'kind':'native_load','name':str(name)})
        raise NoAudioIsolationError('NO_AUDIO_NATIVE_LOAD: '+str(name))
    return loader(name,*args,**kwargs)


class _DenyAudio:
    def find_spec(self,fullname,path=None,target=None):
        if any(fullname==p or fullname.startswith(p+'.') for p in BLOCKED):
            _denied.append({'kind':'import','name':fullname})
            if fullname=='sounddevice':
                # MediaPipe explicitly supports absent optional audio input.
                raise ImportError('NO_AUDIO_OPTIONAL_INPUT_DISABLED: sounddevice')
            raise NoAudioIsolationError('NO_AUDIO_IMPORT: '+fullname)


def _audit(event,args):
    if event=='ctypes.dlopen' and args and _audio_library(args[0]):
        _denied.append({'kind':'ctypes.dlopen','name':str(args[0])})
        raise NoAudioIsolationError('NO_AUDIO_NATIVE_LOAD: '+str(args[0]))


def _loaded_native_audio():
    """Inspect this process, without initializing any audio library/device."""
    if sys.platform=='win32':
        from ctypes import wintypes as w
        kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        psapi=ctypes.WinDLL('psapi',use_last_error=True)
        kernel.GetCurrentProcess.restype=w.HANDLE
        enum=psapi.EnumProcessModules
        enum.argtypes=(w.HANDLE,ctypes.POINTER(w.HMODULE),w.DWORD,ctypes.POINTER(w.DWORD));enum.restype=w.BOOL
        get_name=psapi.GetModuleFileNameExW
        get_name.argtypes=(w.HANDLE,w.HMODULE,w.LPWSTR,w.DWORD);get_name.restype=w.DWORD
        modules=(w.HMODULE*4096)();needed=w.DWORD();handle=kernel.GetCurrentProcess()
        if not enum(handle,modules,ctypes.sizeof(modules),ctypes.byref(needed)) or needed.value>ctypes.sizeof(modules):
            raise NoAudioIsolationError('NO_AUDIO_NATIVE_PREFLIGHT_FAILED')
        names=[]
        for module in modules[:needed.value//ctypes.sizeof(w.HMODULE)]:
            buf=ctypes.create_unicode_buffer(32768)
            if not get_name(handle,module,buf,len(buf)):raise NoAudioIsolationError('NO_AUDIO_NATIVE_PREFLIGHT_FAILED')
            if _audio_library(buf.value):names.append(buf.value)
        return names
    if sys.platform.startswith('linux'):
        return [line for line in Path('/proc/self/maps').read_text().splitlines() if _audio_library(line)]
    raise NoAudioIsolationError('NO_AUDIO_UNSUPPORTED_NATIVE_PREFLIGHT')


def _patch_cffi():
    try:from cffi import FFI
    except ImportError:return  # forbidden audio imports still reject before execution
    if not getattr(FFI.dlopen,'_magc_no_audio',False):
        original=FFI.dlopen
        def guarded(self,name,*args,**kwargs):return native_load(name,lambda n,*a,**k:original(self,n,*a,**k),*args,**kwargs)
        guarded._magc_no_audio=True
        FFI.dlopen=guarded


def install():
    global _installed,_started
    loaded=[name for name in sys.modules if any(name==p or name.startswith(p+'.') for p in BLOCKED)]
    if loaded:raise NoAudioIsolationError('NO_AUDIO_PRELOADED_MODULE: '+','.join(sorted(loaded)))
    if not _installed:
        sys.meta_path.insert(0,_DenyAudio());sys.addaudithook(_audit)
        _started=time.monotonic();_installed=True
    native=_loaded_native_audio()
    if native:raise NoAudioIsolationError('NO_AUDIO_PRELOADED_NATIVE: '+','.join(native))
    _patch_cffi()
    return receipt()


def receipt():
    if not _installed:raise NoAudioIsolationError('NO_AUDIO_GUARD_NOT_INSTALLED')
    return {'schema':'MAGC_NO_AUDIO_GUARD_V1','pid':os.getpid(),'installed':True,
            'installed_monotonic':_started,'preloaded_audio_modules':[],
            'preloaded_audio_libraries':[],'native_load_barriers':['ctypes.audit','cffi.FFI.dlopen'],
            'denied_attempts':list(_denied),'proof':'KNOWN_AUDIO_IMPORT_AND_NATIVE_LOAD_PATHS_GUARDED'}


def prepare_spawn():
    """The interpreter site hook runs before multiprocessing reimports caller main."""
    install()
    root=Path(__file__).resolve().parents[3]
    required=[str(Path(__file__).parent/'bootstrap'),str(root),str(root/'src')]
    current=os.environ.get('PYTHONPATH','').split(os.pathsep)
    os.environ['PYTHONPATH']=os.pathsep.join(dict.fromkeys(required+[p for p in current if p]))
    os.environ['PYTHONDONTWRITEBYTECODE']='1'
