// Only the local hunter owns transient effects. Nothing here is written to a save.
typedef struct { u32 actor,e,out; } Hunter;
typedef struct { bool testing,automatic,ok,launch; } Guard;
static struct {
    Hunter h;
    u32 number,song,fruit;
    int attack,last,draw,weapon,hits,stacks,cursor;
    double until_hit,until_guard;
    bool busy;
    Guard *guard;
    u64 contact,contacts[20];
} s;
static Hunter hunter(void) {
    u32 m=global(0x1885b58),scene=global(0x188ca48);
    Hunter h={0};
    if(!m || !scene || byte(m+40028)) return h;
    u32 slot=word(scene+48);
    if(slot>=4) return h;
    u32 a=word(m+28+slot*4);
    if(!a || !(word(a+5068)&1)) return h;
    u32 e=word(a+5060);
    if(e && word(e+332)!=15 && word(e+396)) h=(Hunter){a,e,word(e+396)};
    return h;
}
static bool active(u32 h) { return s.number && h==s.h.e+4 && word(h+392)==s.h.out && word(h+328)!=15; }
static bool own(u32 a) {
    return a && a==s.h.actor && word(a+5060)==s.h.e && active(s.h.e+4) && (word(a+5068)&1);
}
static bool fruit(u32 id) { return id>=16101 && id<=16131; }
static bool offered(u32 id) { return id>=16201 && id<=16234; }
enum { ticket=16235 };
static bool registered(u32 id) {
    u32 mgr=global(0x18583a8);
    if(!mgr || !word(mgr+28)) return false;
    u32 row=call(0x194228,mgr,id);
    if(!row || word(row+8)!=id || half(row+16)!=id) return false;
    if(id==16000) return byte(row+24)==22 && word(row+28)==25;
    if(fruit(id) || offered(id)) return byte(row+14)==5 && half(row+20)==(fruit(id)?257:0) && byte(row+24)==(fruit(id)?8:36);
    return id==ticket && (word(row+12)&0xffffff)==0x630600;
}
static u32 song(u32 bag) {
    u32 item=0,count=0;
    for(u32 id=16201;id<=16234;id++) {
        u32 n=call(0x19c21c,bag,id);
        if(!n) continue;
        if(item) { LOG("FZ: multiple songs, none spent"); return 0; }
        item=id; count=n;
    }
    if(!item || count>5 || !registered(item)) return 0;
    call(0x19b7fc,bag,item,-1,0);
    if(call(0x19c21c,bag,item)!=count-1) { LOG("FZ: song not consumed"); return 0; }
    report("FZ: song % stock % -> %",item,count,count-1);
    return item;
}
static int bonus(u32 q) {
    int n=s.song==16234?50:0;
    if(s.song==16209) {
        n=100;
        u32 m=global(0x1885b58);
        for(int i=0;i<4;i++) {
            u32 other=word(m+28+4*i);
            if(other && other!=s.h.actor && byte(other+4180)==byte(s.h.actor+4180)) { n=0; break; }
        }
    }
    if(s.fruit==16129) n+=15;
    if(s.fruit==16131) {
        u32 clock=global(0x2126764);
        float fps=clock?real(clock+56):0;
        if(fps>=1 && fps<241) {
            int64_t minutes=((int64_t)call(0x3a5364,q)-word(q+28))/(60*(int)fps);
            n+=minutes<15?0:minutes<20?25:minutes<25?50:minutes<30?100:minutes<35?150:200;
        }
    }
    return n;
}
static bool gathering(u32 a) {
    int m=half(a+9482);
    return half(a+9478)==1 && (m==77 || m==78 || (m>=81 && m<=84) || (m>=209 && m<=214));
}
static void apply(u32 q,bool force) {
    int n=bonus(q);
    if(!force && n==s.attack) return;
    s.attack=n;
    call(0x26fc24,s.h.e);
    int fx=s.song?effects[s.song-16100][0]:0;
    if(fx) report("FZ: flag %=%",fx,call(0x2864c4,s.h.actor,fx));
}
static void reset_targets(void);
CB(frame) {
    if(c!=1) return;
    sigil_frame();
    u32 scene=global(0x188ca48);
    if(!scene) return;
    u32 mode=word(scene+28);
    if(mode>=2 && mode<=4 && s.number) {
        Hunter h=hunter();
        bool rebuild=h.e==s.h.e && h.out==s.h.out && (s.fruit || s.song);
        __builtin_memset(&s,0,sizeof s);
        if(rebuild) call(0x26fc24,h.e);
    }
    if(mode!=5 && mode!=6 && mode!=8) return;
    u32 q=global(0x188ad90),bag=global(0x18584b8);
    if(!q || !bag || byte(q+80)!=2) return;
    u32 desc=word(q+164),id=desc?word(desc+8):0;
    if(!id) return;
    Hunter h=hunter();
    if(!h.actor) return;
    if(id!=s.number) {
        char gear[380]={0}; int n=0;
        for(int i=0;i<30 && n<350;i++) {
            int fx=half(h.out+928+2*i); if(!fx) break;
            n+=format(gear+n,sizeof gear-n,"$(%, %, %)",i?", ":"",half(h.out+6+12*i),(int8_t)byte(h.out+15+12*i),fx);
        }
        report("FZ: quest=% gear=[$]",id,gear);
        __builtin_memset(&s,0,sizeof s);
        reset_targets();
        s.draw=-1;
        s.song=song(bag);
        s.number=id;
    }
    bool changed=h.actor!=s.h.actor || h.e!=s.h.e || h.out!=s.h.out;
    s.h=h;
    if(s.song==16201 && gathering(h.actor) && real(h.actor+5296)==1) putf(h.actor+5296,1.5f);
    apply(q,changed);
}
static bool held(u32 a,u32 id) { return own(a) && registered(id) && (int)call(0x28813c,a,id)>0; }
CB(fruit_motion) {
    u32 a=arg(c,0),group=arg(c,1),motion=arg(c,2),id=arg(c,5);
    if(id!=16000 && !fruit(id)) { next(c); return; }
    put16(group,255); put16(motion,255); put(extra,0);
    if(!held(a,id) || !call(0x2f9238,a,id==16000?23:303,extra)) { skip(c,0); return; }
    put16(group,1); put16(motion,call(0x282f58,a,0,0x4000,0)?109:85);
    skip(c,1);
}
CB(fruit_used) {
    u32 a=arg(c,0),id=half(a+9504);
    if((id!=16000 && !fruit(id)) || !held(a,id)) { next(c); return; }
    u32 before=call(0x28813c,a,id);
    next(c);
    if(!own(a)) return;
    report("FZ: used % stock % -> %",id,before,call(0x28813c,a,id));
    if(a!=hunter().actor) return;
    if(id==16000) {
        u32 status=word(word(a)+0x3ac)-base;
        int seconds=(call(0x2864c4,a,217)==1 || call(0x2864c4,a,319)==1)?900:call(0x2864c4,a,218)==1?396:600;
        for(int i=0;i<2;i++) { putf(a+0x287c+4*i,seconds*60); call(status,a,1,31+i); }
    } else {
        u32 q=global(0x188ad90);
        if(q && byte(q+80)==2) { s.fruit=id; apply(q,true); report("FZ: fruit %",id); }
    }
}
// IDs 352+ are display rows, never addresses in GU's 352-bit bitmap.
static bool has(int fx) {
    if(!s.number) return false;
    if(fx<352) return byte(s.h.out+988+fx/8)&(1<<(fx%8));
    for(int i=0;i<30;i++) {
        int id=half(s.h.out+928+2*i);
        if(id==fx) return true;
        if(!id) break;
    }
    return false;
}
static void set(int fx,bool on) {
    CHECK((u32)fx<352);
    u32 p=s.h.out+988+fx/8,mask=1u<<(fx%8);
    put8(p,on?byte(p)|mask:byte(p)&~mask);
}
CB(admit) {
    u32 fx=arg(c,3),e=arg(c,2),valid=arg(c,0);
    int low=0,high=0,alt=0;
    switch(fx) {
    case 20: case 21: low=high=345; break;
    case 337: case 338: case 186: case 187: low=high=340; break;
    case 349: low=high=354; break;
    case 29: case 30: case 31: low=382-fx; high=353; break;
    case 112: case 113: case 114: low=high=310; alt=355; break;
    }
    if(low && valid) {
        u8 selected[77]; read(valid,selected,sizeof selected);
        u32 out=word(e+396);
        for(int i=0;i<77;i++) {
            int id=half(out+4+12*i);
            if(!id) break;
            if(selected[i]==1 && (id==alt || (id>=low && id<=high))) { result(c,0); return; }
        }
    }
    if(fx>=335 && fx<=355) {
        int w=byte(e+1236);
        bool ranged=fx==349 || fx==350 || fx>=354;
        result(c,w==4 || w==6 || w==10 || (!ranged && w<=18 && w!=5 && w!=15));
    }
}
static void temporary(u32 id) {
    if(!id) return;
    for(const u16 *p=effects[id-16100];*p;p++) {
        int fx=*p;
        if((fx==84 && has(83)) || (fx==253 && (has(251)||has(252))) || (fx==224 && has(221)) || (fx==236 && has(235))) continue;
        switch(fx) {
        case 7: case 10: case 12: case 61: case 64: case 67: case 70: case 73:
        case 156: case 163: case 168: case 213: case 221: case 227: case 251: case 258: set(fx+1,false); break;
        }
        if(fx==251) set(253,false);
        if(fx==338 || fx==344) set(fx-1,false);
        set(fx,true);
    }
}
CB(merge) {
    u32 h=arg(c,0);
    if(!active(h?h:arg(c,2)+4)) return;
    if(has(340)) { set(338,true); set(186,true); }
    else if(has(339)) { set(337,true); set(187,true); }
    if(has(345)) { set(20,true); set(21,true); }
    int fan=has(351)?31:0;
    for(int i=0;i<30;i++) {
        int id=half(s.h.out+928+2*i);
        if(!id) break;
        if(id==352 || id==353) fan=382-id;
        if(id==355) set(310,true);
    }
    if(fan) {
        if(has(29)) fan=29; else if(has(30)) fan=min(30,fan);
        for(int i=29;i<=31;i++) set(i,i==fan);
    }
    temporary(s.song); temporary(s.fruit);
}
CB(resist) {
    u32 id=arg(c,1);
    if(((id==28 && s.fruit==16104) || (id==13 && (s.fruit==16103 || s.song==16212) && !has(235))) && own(arg(c,0))) result(c,1);
}
CB(gather) {
    u32 a=arg(c,0);
    if(s.song!=16208 || !own(a) || half(a+9478)!=1) return;
    int m=half(a+9482);
    if(gathering(a) || (m>=85 && m<=87) || m==90 || m==109 || m==110 || m==312) result(c,1);
}
CB(party) {
    u32 fx=arg(c,1);
    if(((fx==251 && s.song==16215) || (fx==253 && s.song==16214) || (fx==258 && s.fruit==16110)) &&
       arg(c,0)==global(0x1885b58)+128) result(c,1);
}
static void add(u32 h,int off,int n,int cap) {
    int old=i16(h+off),v=min(cap,old+n);
    if(v>old) { put16(h+off,v); put(h+932+(off-820)*2,1); }
}
CB(stats) {
    u32 h=arg(c,0);
    if(!active(h)) return;
    int before=i16(h+826);
    add(h,826,s.attack,1600);
    if(s.last!=s.attack && s.attack>0) {
        report("FZ: attack % -> % (+%)",before,i16(h+826),s.attack); s.last=s.attack;
    }
    if(s.song==16218) add(h,828,100,100);
    switch(s.fruit) {
    case 16102: case 16128: case 16130: add(h,838,s.fruit==16102?120:s.fruit==16128?90:50,2000); break;
    case 16106: for(int i=840;i<=848;i+=2) add(h,i,20,100); break;
    case 16111: add(h,840,30,100); break;
    case 16112: add(h,842,30,100); break;
    case 16113: add(h,848,30,100); break;
    case 16116: add(h,844,30,100); break;
    case 16117: add(h,846,30,100); break;
    }
}
CB(recovery) {
    u32 a=arg(c,0);
    if(s.fruit!=16107 || !own(a) || has(221) || has(271) || has(289)) { next(c); return; }
    float before=real(a+5096); next(c);
    float after=real(a+5096);
    if(after>0 && after<before) { float v=after-real(a+28); putf(a+5096,v>0?v:0); }
}
