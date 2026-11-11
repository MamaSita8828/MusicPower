"""Actual accepted-command ledger; device creation is never automatic."""
from numbers import Real
import time
from musicpower.music.models import MusicCommand as Cmd, MusicCommandType as K
from ..executor import VirtualExecutor, command_dict


class BlockedForLive(RuntimeError):pass


def require_audio_authority():
    raise BlockedForLive('BLOCKED_FOR_LIVE_AUDIO: separate owner-approved hardware smoke and independent backend/deadline acceptance required')


class HardwareExecutor:
    """Synchronous backend boundary, isolated from vision. Not a hard real-time executor.

    Backend must already be initialized by an authorized future integration.
    Blocking native calls cannot be bounded here; CLI therefore never enables it.
    """
    def __init__(self,backend):
        self.backend=backend;self.epoch=0;self.notes=set();self.programs={};self.bends={};self.expressions={}
        self.mode=VirtualExecutor().mode;self.log=[];self.indeterminate=False
        self.uncertain=set();self.revoked=False;self.closed=False;self.seen=set();self.last_r=0.

    def revoke(self):self.revoked=True

    def _apply(self,c):
        if c.type is K.NOTE_ON:self.notes.add((c.channel,c.value))
        elif c.type is K.NOTE_OFF:
            self.notes.discard((c.channel,c.value));self.uncertain.discard((c.channel,c.value))
        elif c.type is K.ALL_NOTES_OFF:
            self.notes={n for n in self.notes if n[0]!=c.channel};self.uncertain={n for n in self.uncertain if n[0]!=c.channel}
        elif c.type is K.PROGRAM_CHANGE:self.programs[c.channel]=c.value
        elif c.type is K.PITCH_BEND:self.bends[c.channel]=c.value
        elif c.type is K.EXPRESSION:self.expressions[c.channel]=c.value

    def execute(self,commands,epoch,r,identity,*,mode=None,allow_on=True):
        preview=VirtualExecutor();preview.epoch=self.epoch;preview.notes=set(self.notes)
        preview.mode=self.mode;preview.last_r=self.last_r;preview.seen=set(self.seen)
        allowed=allow_on and not self.revoked and not self.closed
        if not preview.execute(commands,epoch,r,identity,mode=mode,allow_on=allowed):
            self.log.append(preview.log[-1]|{'status':'HARDWARE_REJECTED'});return False
        actual=list(commands)
        if not allow_on:
            actual=[Cmd(K.NOTE_OFF,n,channel=ch) for ch,n in sorted(self.uncertain) if (ch,n) not in self.notes]+actual
        accepted=[];failures=[];attempts=[];self.last_r=r
        operations={K.NOTE_ON:'note_on',K.NOTE_OFF:'note_off',K.PROGRAM_CHANGE:'program_change',
                    K.PITCH_BEND:'pitch_bend',K.EXPRESSION:'expression',K.ALL_NOTES_OFF:'all_notes_off'}
        for c in actual:
            started=time.monotonic()
            try:
                if c.type in (K.NOTE_ON,K.PROGRAM_CHANGE) and (self.revoked or self.closed or epoch!=self.epoch):raise RuntimeError('revoked/old epoch')
                args=() if c.type is K.ALL_NOTES_OFF else (c.value,c.velocity) if c.type is K.NOTE_ON else (c.value,)
                result=getattr(self.backend,operations[c.type])(*args,channel=c.channel)
                if result is False or (isinstance(result,Real) and result<0):raise RuntimeError('backend rejected command')
                self._apply(c);accepted.append(command_dict(c))
                attempts.append({'command':command_dict(c),'api_start_monotonic':started,'api_end_monotonic':time.monotonic(),'result':'API_RETURNED'})
            except Exception as cause:
                if c.type is K.NOTE_ON:self.uncertain.add((c.channel,c.value))
                self.indeterminate=True;self.revoked=True
                attempts.append({'command':command_dict(c),'api_start_monotonic':started,'api_end_monotonic':time.monotonic(),'result':'API_FAILED'})
                failures.append(f'{type(cause).__name__}: {cause}')
                if not allow_on:continue  # cleanup always attempts all safety operations
                self.log.append({'status':'HARDWARE_INDETERMINATE','epoch':epoch,'r':r,'identity':identity,
                                 'commands':[command_dict(x) for x in actual],'accepted_prefix':accepted,
                                 'attempts':attempts,'reason':failures[-1]})
                return False
        if failures:
            self.log.append({'status':'HARDWARE_INDETERMINATE','epoch':epoch,'r':r,'identity':identity,
                             'commands':[command_dict(x) for x in actual],'accepted_effects':accepted,
                             'attempts':attempts,'failures':failures})
            return False
        self.seen.add(identity)
        if mode is not None:self.mode=mode
        self.log.append({'status':'HARDWARE_DISPATCHED','epoch':epoch,'r':r,'identity':identity,
                         'commands':accepted,'notes':[list(n) for n in sorted(self.notes)],'mode':self.mode.value,'attempts':attempts})
        return True

    def close(self,r):
        if self.closed:return
        self.revoke()
        cleanup=tuple([Cmd(K.NOTE_OFF,n,channel=ch) for ch,n in sorted(self.notes)]+[Cmd(K.ALL_NOTES_OFF),Cmd(K.PITCH_BEND,8192)])
        self.execute(cleanup,self.epoch,max(r,self.last_r),f'close:{len(self.log)}',allow_on=False)
        try:self.backend.close()
        except Exception as cause:
            self.indeterminate=True;self.log.append({'status':'HARDWARE_CLOSE_FAILED','reason':str(cause)})
        self.closed=True
