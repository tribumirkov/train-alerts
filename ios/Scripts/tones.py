import math,struct,wave
for name,notes in [('harbor',[392,493.88,587.33]),('chime',[659.25,880,987.77,1318.51])]:
    with wave.open("App/"+name+".wav","wb") as w:
        w.setparams((1,2,44100,0,'NONE',''))
        def sample(t):
            return sum(math.sin(2*math.pi*f*(t-i*.43))*math.exp(-3.1*(t-i*.43))*min(1,(t-i*.43)*60) for i,f in enumerate(notes) if t>=i*.43)
        w.writeframes(b''.join(struct.pack("<h",int(15800*sample(i/44100))) for i in range(44100*4)))
