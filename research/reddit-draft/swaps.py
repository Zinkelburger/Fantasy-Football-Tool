"""What single picks cost the owner's real 2026 team (README.md, The real family).   swaps.py, after real_room.py"""
import real_room as R, json, concurrent.futures as cf, numpy as np
sw={'as drafted':[], 'Achane>Chase Brown':[("De'Von Achane",'Chase Brown')],'Godwin>Hubbard':[('Chris Godwin Jr.','Chuba Hubbard')],'Najee>Stafford':[('Najee Harris','Matthew Stafford')],'Parker Washington>DJ Moore':[('Parker Washington','DJ Moore')],
'Skattebo>Etienne':[('Cam Skattebo','Travis Etienne')],'Diggs>Tyjae Spears':[('Stefon Diggs','Tyjae Spears')],'Diggs>Aaron Jones':[('Stefon Diggs','Aaron Jones')],'Godwin>Hubbard + Najee>Stafford':[('Chris Godwin Jr.','Chuba Hubbard'),('Najee Harris','Matthew Stafford')]}
def f(n):
    pool,_,_,me=R.real(2026); id={p.name:p.pid for p in pool}; r=[list(x) for x in R.draft(2026)]
    for a,b in sw[n]:
        a,b=id[a],id[b]
        for k,x in enumerate(r):
            if k!=me and b in x: x[x.index(b)]=a
        r[me][r[me].index(a)]=b
    return n,R.season(2026,r,n=60)[me]
def g(r): return r['arm'],R.season(2026,r['rosters'],n=30)[r['seat']][0]
if __name__=='__main__':
    me=R.real(2026)[3]
    runs=[json.loads(p.read_text()) for a in('files','board','names') for p in sorted(R.OUT.glob(a+'_*.json'))]
    with cf.ProcessPoolExecutor(8) as ex:
        a=ex.map(f,sw); got=ex.map(g,[r for r in runs if r['seat']==me])
        for n,x in a: print(f"{n:36} all-play {x[0]:.3f} wins {x[1]:.1f} pts {x[2]:.0f}")
        got=list(got)
    for a in('files','board','names'):
        v=sorted(x for b,x in got if b==a); print(a,np.round(v,2),'above yours',sum(x>.462 for x in v))
    b=json.loads((R.OUT/'board.json').read_text()); d=[np.mean([y[0]-x[0] for x,y in v]) for v in b.values()]; m=np.mean(d); h=2.447*np.std(d,ddof=1)/7**.5
    print('7 seasons board-real %.3f (%.3f,%.3f)'%(m,m-h,m+h),'wins %.2f'%np.mean([np.mean([y[1]-x[1] for x,y in v]) for v in b.values()]))
