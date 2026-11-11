"""Atomic deterministic virtual MIDI, with explicit non-hardware fault semantics."""
from musicpower.music.models import MusicCommand, MusicCommandType as K, PitchMode
from .policies import finite


def command_dict(c):
    return {'type':c.type.value,'value':c.value,'velocity':c.velocity,'channel':c.channel}


class VirtualExecutor:
    def __init__(self):
        self.epoch=0
        self.notes=set()
        self.programs={}
        self.bends={}
        self.expressions={}
        self.mode=PitchMode.SCALE
        self.log=[]
        self.seen=set()
        self.indeterminate=False  # latched evidence of injected partial failure
        self.fail_next=None
        self.last_r=0.

    def execute(self,commands,epoch,r,identity,*,mode=None,allow_on=True):
        """Validate a whole AIR batch, then commit. A rejected batch has no effects."""
        logged_r=None
        try:
            r=finite(r,'dispatch arrival')
            logged_r=r
            if r<self.last_r: raise ValueError('dispatch clock decreased')
            if type(epoch) is not int or epoch!=self.epoch: raise ValueError('epoch')
            if type(identity) is not str or not identity: raise ValueError('identity')
            if identity in self.seen: raise ValueError('duplicate identity')
            if type(commands) is not tuple: raise ValueError('commands must be tuple')
            if mode is not None and type(mode) is not PitchMode: raise ValueError('mode')
            notes,programs,bends,expressions=set(self.notes),dict(self.programs),dict(self.bends),dict(self.expressions)
            for c in commands:
                if type(c) is not MusicCommand: raise ValueError('command type')
                MusicCommand(c.type,c.value,c.velocity,c.channel)  # revalidate at trust boundary
                if c.channel!=0: raise ValueError('AIR channel must be 0')
                if c.type is K.NOTE_ON:
                    if not allow_on or notes: raise ValueError('late/overlapping NOTE_ON')
                    notes.add((c.channel,c.value))
                elif c.type is K.NOTE_OFF: notes.discard((c.channel,c.value))
                elif c.type is K.ALL_NOTES_OFF:
                    notes={n for n in notes if n[0]!=c.channel}
                elif c.type is K.PROGRAM_CHANGE:
                    if notes or not allow_on: raise ValueError('unsafe PROGRAM_CHANGE')
                    programs[c.channel]=c.value
                elif c.type is K.PITCH_BEND: bends[c.channel]=c.value
                elif c.type is K.EXPRESSION: expressions[c.channel]=c.value
            if mode is not None and mode is not self.mode and notes:
                raise ValueError('mode change requires NOTE_OFF')
        except (ValueError,TypeError) as cause:
            self.log.append({'status':'VIRTUAL_REJECTED','epoch':epoch if type(epoch) is int else None,
                             'r':logged_r,'identity':identity if type(identity) is str else None,
                             'commands':[],'reason':str(cause)})
            return False
        payload=[command_dict(c) for c in commands]
        self.last_r=r
        fault,self.fail_next=self.fail_next,None
        if fault:
            if fault=='partial':
                # Deliberately non-atomic external-fault model; never primary replay.
                # Unknown external effects remain indeterminate even after cleanup.
                self.indeterminate=True
                if commands and commands[0].type is K.NOTE_OFF:
                    self.notes.discard((commands[0].channel,commands[0].value))
                elif commands and commands[0].type is K.NOTE_ON:
                    self.notes.add((commands[0].channel,commands[0].value))
            self.log.append({'status':'VIRTUAL_PARTIAL' if fault=='partial' else 'VIRTUAL_REJECTED',
                             'epoch':epoch,'r':r,'identity':identity,'commands':payload,
                             'reason':'INJECTED_FAULT','indeterminate':self.indeterminate})
            return False
        self.notes,self.programs,self.bends,self.expressions=notes,programs,bends,expressions
        if mode is not None: self.mode=mode
        self.seen.add(identity)
        self.log.append({'status':'VIRTUAL_ACCEPTED','epoch':epoch,'r':r,
                         'identity':identity,'commands':payload,'mode':self.mode.value,
                         'notes':[list(n) for n in sorted(notes)]})
        return True
