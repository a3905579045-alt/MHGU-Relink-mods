// Effect counters belong to a single local actor and model. Never modify a shared motion table.
static const u32 vtables[]={0x1749a88,0x174a354,0x174ac20,0x174b4f0,0x174bdc4,0,0x174c694,
    0x174cf64,0x174d838,0x174e110,0x174e9e0,0x174f2b4,0x174fb80,[17]=0x1749a88};
typedef struct { u32 enemy,h,sn,instance; int zone,tier,form; double tick; bool dance,boost,matched; } Contact;
typedef struct { u32 ptr,val; } Projectile;
static struct {
    u32 actor;
    double age,tick,ttl,fraction,shot,sample,split;
    int n,ex,heat,edge,counter,hits,duration,clock,form,tier,drill;
    bool dance,spent,logged;
    Contact contacts[16]; int slot;
    Projectile arrows[64],shots[128]; int na,ns;
} mv;
static u32 move_key;
static int wk,hud;
static Bonus boost;
#define MOVE(id) (boost.move[M_##id])
static bool between(int x,int a,int b) { return x>=a && x<=b; }
static void bar(int y,const char *text,double value,double cap) {
    rm_ui_text_at(0,y,text,length(text),0xffefc4ff);
    rm_ui_progress(85,y+5,103,8,cap>0?value/cap:0,0xffbc59ff,0x18212bdf);
}
RM_EXPORT("meter_draw") void meter_draw(void) {
    if(!mv.actor || !move_key) return;
    char buf[40];
    if(MOVE(heat)) { fmt(buf,"炮热 %",mv.heat); bar(0,buf,mv.heat,100); }
    else if(MOVE(just)) {
        double t=mv.tick-mv.shot;
        bar(0,t>=42 && t<=78?"J  发射":"J  等待",t<=78?(t<42?t:42):0,42);
    } else {
        if(MOVE(ex)) { fmt(buf,"EX %",mv.ex); bar(0,buf,mv.ex,2500); }
        fmt(buf,"连击 %",mv.hits/500); bar(MOVE(ex)?21:0,buf,mv.ttl,mv.duration);
    }
}
static void reset_move(u32 a) {
    __builtin_memset(&mv,0,sizeof mv); mv.actor=a; mv.n=-2; mv.drill=-1; mv.shot=mv.sample=-1000;
}
static void bind_moves(u32 key,Bonus t) {
    if(hud>0) rm_ui_panel_remove(hud);
    hud=0; wk=wkind(key); boost=t; move_key=key && wk<COUNT(vtables) && vtables[wk]?key:0;
    reset_move(0);
    if(move_key && (MOVE(ex) || MOVE(combo) || MOVE(heat) || MOVE(just))) {
        hud=rm_ui_panel_ex(RM_STR("纹章"),RM_STR("meter_draw"),0,1,26,155,1,218,MOVE(ex)?62:42);
        if(hud<1) rm_log(2,RM_STR("Sigil: meter unavailable"));
    }
}
static bool moving(u32 a) {
    if(!move_key || !a) return false;
    Hunter h=hunter(); if(h.actor!=a) return false;
    if(word(global(0x188ca48)+28)!=5 || !alive(a,vtables[wk]) || weapon(h)!=move_key) {
        if(mv.actor) reset_move(0);
        return false;
    }
    if(mv.actor!=a) reset_move(a);
    return true;
}
static int action(u32 a) {
    if(half(a+9478)!=16) return -1;
    int n=half(a+9482); return wk==17?(between(n,0x8000,0x80ff)?n-0x8000:-1):n;
}
static bool dance(int n) { return wk==11?n==18:n==57 || n==58 || between(n,118,126) || n==137 || n==138; }
static bool sweep(int n) { return !n || n==9 || n==44; }
static bool spin(int n) { return n==16 || n==24 || n==25; }
static void enter(u32 a,int n) {
    if(mv.n==n) return;
    mv.n=n; mv.age=0; mv.spent=false;
    if(MOVE(ex)) {
        if(!dance(n)) mv.dance=false;
        else if(!mv.dance && mv.ex>=500 && (wk==11 || n==57 || n==137 || n==138)) { mv.ex-=500; mv.dance=true; }
    }
    if(MOVE(polish)) {
        if(n==13) mv.edge=2;
        else if(n==14) mv.edge=0;
        else if(spin(n) && mv.edge) mv.edge=min(4,mv.edge+1);
    }
    if(MOVE(fade) && (n==8 || n==11) && real(a+11072)<10) putf(a+11072,10);
}
static void decay(u32 a,int n,double dt) {
    bool slow=false; double air=1;
    if(wk==17) {
        int group=half(a+9478),slot=half(a+9482);
        slow=(group==1 && slot==6) || (group==32 && between(slot,3,5)) || n==6 || n==7 || n==35 || n==39 || n==46 ||
            n==59 || n==63 || n==67 || between(n,75,81) || n==84 || n==85 || between(n,100,113) || n==136 || n==200 || between(n,202,209);
        if(n==11 || n==12 || n==23 || between(n,40,43) || between(n,114,117)) air=between(half(a+1204),1022,1027)?.25:.5;
        else if(n==9 || n==25 || n==26 || n==34 || between(n,52,56) || between(n,143,152)) air=.5;
    }
    mv.fraction+=dt; int steps=(int)(mv.fraction/2)*2; mv.fraction-=steps;
    mv.ttl-=steps*air*(slow?.25:1); if(mv.ttl<=0) { mv.ttl=0; mv.hits=0; }
}
// Fold the GU turn into a quadrant. The omitted term on [0,pi/2] is < 7e-10.
static double sine(u16 yaw) {
    int n=yaw&32767; double x=min(n,32768-n)*(3.141592653589793/32768),v=x*x;
    double y=x*(1-v/6*(1-v/20*(1-v/42*(1-v/72*(1-v/110*(1-v/156))))));
    return yaw&32768?-y:y;
}
static void step_actor(u32 a,u16 yaw,double speed) {
    float old[3]; read(a+4112,old,12);
    write(a+4112,(float[]){speed*sine(yaw),0,speed*sine(yaw+16384)},12);
    u32 out; bool ok=invoke(base+0x539efc,&a,1,&out); write(a+4112,old,12); CHECK(ok);
}
CB(move_update) {
    u32 a=arg(c,0); if(!moving(a)) return;
    float dt=real(a+28); if(!(dt>0 && dt<=8)) return;
    int n=action(a); enter(a,n); mv.tick+=dt; mv.age+=dt;
    if(mv.ttl>0) decay(a,n,dt);
    if(wk==17) return;
    if(n<0) { if(mv.edge && !drawn(a)) mv.edge=0; return; }
    if(MOVE(shift) && (n==28 || n==29) && mv.age>=26 && mv.age<54) step_actor(a,half(a+4076)+(n==28?16384:-16384),3);
    if((byte(a+5172)&64) || (byte(a+10096)&1)) return;
    if(MOVE(chain) && n==2 && !mv.spent && (half(a+5112)&32) && !(half(a+5108)&0x140)) {
        float f=real(a+1280); if(f>=60 && f<=98) { mv.spent=true; call(0x2ab670,a,16,0,0); }
    }
    bool run=MOVE(run) && (n==22 || n==23) && (half(a+5108)&64);
    if((run || (MOVE(charge) && (n==9 || n==35 || n==46))) && call(0x27e608,a,0)) step_actor(a,call(0x27f5d0,a),run?1.5*MOVE(run):2);
}
static bool window(u32 a,u16 angle) {
    if(!(MOVE(guard) || MOVE(riposte)) || !moving(a)) return false;
    int n=action(a);
    if(!((MOVE(riposte) && sweep(n)) || (MOVE(guard) && (!n || n==1 || n==21 || n==35)))) return false;
    enter(a,n); if(mv.spent || mv.age>=14 || real(a+5088)<150) return false;
    int flags=half(a+12820),k=byte(a+12822);
    if(i16(a+12828)<0 || (flags&256) || between(k,25,29) || k==58 || k==67 || k==68 || k==70) return false;
    if(call(0x2864c4,a,334)==1) return true;
    if((flags&32) && !call(0x2864c4,a,171) && !call(0x2864c4,a,317)) return false;
    int d=(int16_t)(half(a+5280)-angle);
    return (flags&64) || max(d,-d)<=(MOVE(guard)?21845:16384);
}
CB(move_direction) { if(!rm_call_result(c) && window(arg(c,0),arg(c,1))) result(c,1); }
static bool block(int c) {
    u32 a=arg(c,0);
    if(!move_key || !(MOVE(guard) || MOVE(riposte)) || !window(a,half(a+12824)) || call(0x27bcd0,a)!=1) return false;
    u32 d=arg(c,2),sp=arg(c,3); if(!d || !sp || !word(d)) return false;
    mv.spent=true; put(d,0); put8(sp,0);
    if(MOVE(guard)) { int heal=min(10,i16(a+5080)-i16(a+5078)); if(heal>0) call(0x2a451c,a,heal,0); }
    else mv.counter=2*MOVE(riposte);
    skip(c,1); return true;
}
static void power(u32 h,int pct) {
    int v=i16(h+56); if(pct!=100 && v>0) put16(h+56,min(32767,max(1,v*pct/100)));
}
CB(blade) {
    if(!move_key || wk==17) return;
    u32 a=arg(c,0),h=arg(c,1);
    if(!h || byte(h+16) || word(h+12)!=a || arg(c,2)==h+192 || !moving(a)) return;
    int n=action(a),g=word(h+136); if(n<0 || word(h+132)!=word(a+12700)) return;
    enter(a,n);
    bool up=(MOVE(chain) && n<=2 && !g) || (MOVE(sweep) && sweep(n) && !g) || (MOVE(slash) && spin(n)) ||
        (MOVE(upper) && n==4 && g==4) || (MOVE(finish) && n==6) || (MOVE(fade) && (n==8 || n==11)) ||
        (MOVE(lunge) && (n==23 || n==25)) || (MOVE(arc) && n==3) ||
        (MOVE(play) && !g && (n==11 || n==15 || n==16 || between(n,22,43) || n==49 || n==50)) ||
        (MOVE(poke) && (n==18 || n==54) && g==1) || (MOVE(rise) && n==46);
    int pct=up?125:100;
    if(MOVE(riposte) && sweep(n) && !g) { pct+=mv.counter*10; mv.counter=0; }
    if(wk==11 && g<=1) pct+=mv.edge*5+(MOVE(combo)?mv.hits/500*3:0)+(mv.dance?50:0);
    power(h,pct);
}
CB(stance_meter) {
    if(!move_key || wk!=17 || !mv.actor) return;
    u32 sprite=arg(c,0),p=arg(c,1);
    if(!sprite || !p || word(sprite+256)!=0x465a5446) return;
    float x=real(p),y=real(p+4);
    if(!(x>=0 && x<4608 && y>=0 && y<1008) || (int)(x/144)*144!=x || (int)(y/72)*72!=y || real(p+8)!=x+144 || real(p+12)!=y+72) return;
    int i=x/144+32*(y/72);
    if(i<130) { mv.form=i<65?1:2; mv.clock=i%65; mv.tier=0; mv.sample=mv.tick; }
    else if(between(i,131,135) && mv.clock) mv.tier=i-130;
}
static void charge_chain(Contact v) {
    u32 status=word(v.enemy+5160); if(!status) return;
    int sum=0,n=0,value=v.zone>=8?100:0;
    for(int i=0;i<8;i++) {
        u32 row=word(status+1048+i*4); int z=row?byte(row+1):0;
        if(z) { n++; sum+=z; }
        if(i==v.zone) value=z;
    }
    if(!sum || !value) return;
    int gain=((v.zone>=8?100:value*n*100/sum)*2+4)/5;
    if(v.form==1) gain=gain*12/10;
    if(!gain) return;
    int tier=max(mv.hits/500,v.tier); mv.duration=(300-18*tier)*(MOVE(combo)?3:2); mv.ttl=mv.duration;
    mv.hits=min(2500,max(mv.hits,tier*500)+gain);
    static const int gains[]={1000,1250,1500,2000,2500,3000};
    if(MOVE(ex) && !v.dance) mv.ex=min(2500,mv.ex+gain*gains[mv.hits/500]/1000*3/2);
    if(!mv.logged) {
        report("Sigil: stance=% tier=% zone=% gain=% EX=% clock=% form=$",wk,v.tier,v.zone,gain,mv.ex,mv.duration,v.form==1?"short":v.form==2?"long":"GU");
        mv.logged=true;
    }
}
static Contact *contact_for(u32 enemy) {
    for(int i=0;i<COUNT(mv.contacts);i++) if(mv.contacts[i].enemy==enemy) return mv.contacts+i;
    return 0;
}
CB(capture_hit) {
    if(!move_key || !(MOVE(ex) || MOVE(combo))) return;
    u32 h=arg(c,1),enemy=arg(c,2),part=arg(c,6);
    if(!h || !enemy || !part || byte(h+109)!=1 || byte(h+16)) return;
    u32 a=word(h+12); if(!moving(a)) return;
    int n=action(a); if(n<0 || (wk==17?(h!=a+12320 && h!=a+12504):word(h+132)!=word(a+12700))) return;
    enter(a,n); bool fresh=mv.tick-mv.sample<=4;
    Contact *v=contact_for(enemy); if(!v) v=&mv.contacts[mv.slot++%COUNT(mv.contacts)];
    *v=(Contact){enemy,h,half(h+52),0,byte(part+6),fresh?mv.tier:0,fresh?mv.form:0,mv.tick,dance(n),mv.dance,false};
}
static void matched(int c,bool settled) {
    u32 h[31]; if(!move_key || !(MOVE(ex) || MOVE(combo)) || rm_hit_context(c,h)!=1 || !h[3]) return;
    Contact *p=contact_for(h[3]); if(!p) return;
    Contact v=*p; if(settled) p->enemy=0;
    if(!h[2] || h[24]!=1 || h[28] || h[12]!=v.h || h[13]!=v.sn || h[0]!=mv.actor || mv.tick-v.tick>4 || !moving(h[0])) return;
    if(settled) {
        if(v.matched && h[26] && h[27] && h[25] && h[29]==1 && h[18]==v.instance) charge_chain(v);
    } else {
        p->matched=true; p->instance=h[18];
        if(wk!=17) return;
        int pct=MOVE(combo) && mv.ttl>0 && mv.ttl<=mv.duration/3?max(0,mv.hits/500-v.tier)*3:0;
        if(v.boost) pct+=50;
        int d=arg(c,2); if(pct && d>0 && d<32768) set_arg(c,2,min(32767,d*(100+pct)/100));
    }
}
CB(hit_damage) { matched(c,false); }
CB(hit_settle) { matched(c,true); }
static Projectile *tracking(Projectile *list,int n,int *cursor,u32 p) {
    for(int i=0;i<n;i++) if(list[i].ptr==p) return list+i;
    Projectile *row=list+*cursor; *cursor=(*cursor+1)%n; *row=(Projectile){p,~0u}; return row;
}
#define TRACK(name,n,p) tracking(mv.name,COUNT(mv.name),&mv.n,p)
CB(pierce) {
    if(!move_key || !MOVE(pierce)) return;
    u32 shell=arg(c,0),p=arg(c,1);
    TRACK(arrows,na,shell)->val=0;
    if(!p || word(p)!=base+0x17619e8 || word(p+4)!=52 || !byte(p+33) || half(p+20)) return;
    int row=byte(p+34); u32 a=word(p+12);
    if(between(row,1,15) && moving(a) && action(a)==37) { put8(p+34,11+(row-1)%5); TRACK(arrows,na,shell)->val=p; }
}
static int projectile(u32 a,u32 h) {
    u32 shell=word(h+12),p=shell?word(shell+4972):0;
    if(!p || word(p+12)!=a) return 0;
    u32 family=word(p+4),id=word(p+8);
    if(MOVE(pierce) && family==52 && between(id,10,14) && TRACK(arrows,na,shell)->val==p) return M_pierce;
    Projectile *v=TRACK(shots,ns,h); u32 sn=half(h+52); if(v->val==sn) return 0;
    v->val=sn;
    if(MOVE(stun) && family==46 && id<=1) {
        int ko=byte(h+86); if(ko<128) put8(h+86,min(127,ko+30));
    } else if(family==42 && (MOVE(just) || MOVE(heat))) {
        double dt=mv.tick-mv.shot;
        if(MOVE(just) && dt>=42 && dt<=78) power(h,130);
        if(MOVE(heat)) {
            if(mv.heat==100) { mv.heat=0; power(h,150); } else mv.heat+=25;
        }
        mv.shot=mv.tick;
    }
    return 0;
}
static void stretch(u32 p,u32 a,int mode) {
    int form=byte(p); if(form!=1 && form!=2) return;
    float x=real(p+8),y=real(p+12),z=real(p+16);
    if(mode==M_reach) {
        float ax=real(a+64),az=real(a+72);
        for(int i=8;i<=8+(form-1)*12;i+=12) {
            float px=real(p+i),pz=real(p+i+8);
            putf(p+i,px+(px-ax)*.2); putf(p+i+8,pz+(pz-az)*.2);
        }
        putf(p+4,real(p+4)*1.2);
    } else if(mode==M_rise) {
        put8(p,2); write(p+20,(float[]){x,y+160,z},12);
    } else {
        u16 yaw=half((mode==M_arc?a:word(a+12))+4076);
        double d=mode==M_arc?120:45,dx=sine(yaw+16384)*d,dz=-sine(yaw)*d;
        put8(p,2); write(p+8,(float[]){x-dx,y,z-dz,x+dx,y,z+dz},24);
    }
}
static void expand(u32 h,int n) {
    if(!move_key || wk==17 || n<1 || n>64) return;
    u32 m=global(0x1857830),slot=word(h+28),a;
    if(!m || slot>=64 || slot+n>word(m+10288) || word(m+10288)>64) return;
    int mode=0;
    if(byte(h+16)==2 && !byte(h+110)) {
        a=word(h+112); if(!moving(a)) return;
        mode=projectile(a,h); a=h;
    } else if(!byte(h+16)) {
        a=word(h+12); if(!moving(a) || word(h+132)!=word(a+12700)) return;
        int act=action(a); u32 group=word(h+136); if(act<0) return;
        if(MOVE(drill) && act==4 && !group) {
            int sn=half(h+52);
            if(mv.drill!=sn) { mv.drill=sn; mv.split=mv.tick+13; }
            else if(mv.split && mv.tick>=mv.split) {
                mv.split=0; mv.drill=call(0x16b920,m); put16(h+52,mv.drill); power(h,50);
            }
        }
        if(MOVE(reach) && (((wk==0 || wk==1 || wk==3 || wk==7) && !group) || (wk==11 && group<=1) || (wk==2 && group<=4))) mode=M_reach;
        else if(MOVE(rise) && act==46) mode=M_rise;
        else if(MOVE(arc) && act==3) mode=M_arc;
    }
    if(mode) for(int i=0;i<n;i++) stretch(m+8240+32*(slot+i),a,mode);
}
