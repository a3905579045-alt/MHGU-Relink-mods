typedef struct { int rate,decay,active_decay,grace,seconds; } Rule;
static const Rule rules[256]={
    {960,250,550,180,55},{350,130,1435,60,30},{880,250,688,180,50},
    {550,175,942,120,35},{660,200,700,120,45},[6]={250,100,1450,60,30},{550,150,1425,120,30},
    [8]={.seconds=40},{550,175,942,120,40},{300,120,960,120,35},{250,100,1450,60,30},{770,225,925,180,40},
    [13]={.seconds=30},{.seconds=40}
};
typedef struct { int n,initial,gain; int64_t start; bool prior; } Part;
typedef struct {
    u32 enemy,status,serial;
    int active,grace,pulse,nkeys;
    int64_t tick,block,ends,last;
    Part parts[256];
    struct { u64 key; u8 part,bonus; } keys[256];
} Target;
static Target targets[10];
static int area,weapon_type;
static void reset_targets(void) { __builtin_memset(targets,0,sizeof targets); }
static void advance(Target *t,int64_t now,const Rule *r) {
    if(!r->rate) {
        if(t->active>=0 && now>=t->ends) {
            t->active=-1;
            for(int i=0;i<256;i++) t->parts[i].n=0;
        }
        return;
    }
    while(t->tick+2<=now) {
        t->tick+=2;
        if(t->tick>=t->ends) t->active=-1;
        if(t->tick<t->block) continue;
        if(t->grace>=2) t->grace-=2;
        else if(t->pulse>=2) t->pulse-=2;
        else {
            t->pulse=600;
            bool any=false;
            for(int i=0;i<256;i++) {
                Part *p=t->parts+i;
                if(t->active<0 || t->active==i) p->n=max(0,p->n-(t->active>=0?r->active_decay:r->decay));
                if(p->n) any=true;
            }
            if(!any && t->active<0) { t->tick=now; break; }
        }
    }
    if(now>=t->ends) t->active=-1;
}
static int accumulate(Target *t,int i,int64_t now,const Rule *r,int power) {
    if(t->active>=0) return t->active==i?5:0;
    if(power<=0) return 0;
    Part *p=t->parts+i;
    if(r->rate) {
        if(now<t->block) { t->grace=0; return 0; }
        t->grace=r->grace;
        if(!p->gain || now-p->start>=60) { p->start=now; p->initial=p->n; p->gain=0; }
        p->gain+=r->rate;
        if(p->gain>=1200) { t->block=p->start+60; p->n=p->initial+1200; } else p->n+=r->rate;
        for(int j=0;j<256;j++) if(j!=i) t->parts[j].n=max(0,t->parts[j].n-r->decay);
        if(p->n<5000) return 0;
        p->n=5000; t->grace=0; t->pulse=600;
    } else {
        p->n+=power;
        if(p->n<(p->prior?180:300)) return 0;
        p->prior=true;
    }
    t->active=i; t->ends=now+60*r->seconds;
    return 0;
}
static int breakthrough(int w,u32 hit,u32 enemy,int part) {
    int src=byte(hit+16),type=byte(hit+58);
    const Rule *r=rules+w;
    if(type==29 || type==66 || !r->seconds) return 0;
    if(!((src==0 && word(hit+12)==s.h.actor) || (src==2 && !byte(hit+110) && word(hit+112)==s.h.actor))) return 0;
    u32 m=global(0x1851fe0);
    if(!m) return 0;
    int z=byte(s.h.actor+0x1054);
    int64_t now=__builtin_floor(clock_time()*60);
    if(area!=z || weapon_type!=w) { reset_targets(); area=z; weapon_type=w; }
    Target *target=0; bool other=false;
    for(int i=0;i<10;i++) {
        u32 e=word(m+28+i*4);
        Target *t=targets+i;
        if(t->enemy && (e!=t->enemy || word(e+0x1428)!=t->status || half(t->status+0x1b6)!=t->serial ||
            byte(e+0x1054)!=z || (int)word(t->status+0x370)<=0)) t->enemy=0;
        if(t->enemy) advance(t,now,r);
        if(e==enemy) {
            if(!t->enemy) {
                u32 st=word(e+0x1428),id=half(e+0xb5f0);
                if(!st || (id&0x1000) || (id&255)==12 || byte(e+0x1054)!=z || (int)word(st+0x370)<=0) return 0;
                __builtin_memset(t,0,sizeof *t);
                t->enemy=e; t->status=st; t->serial=half(st+0x1b6); t->active=-1; t->tick=t->block=now; t->pulse=600;
            }
            target=t;
        } else if(t->enemy && t->active>=0) other=true;
    }
    if(!target || other) return 0;
    if(target->last!=now) { target->last=now; target->nkeys=0; }
    u64 key=((u64)hit<<16)|half(hit+52);
    for(int i=0;i<target->nkeys;i++) if(target->keys[i].key==key) return target->keys[i].part==part?target->keys[i].bonus:0;
    if(target->nkeys>=COUNT(target->keys)) return 0;
    int i=target->nkeys++;
    target->keys[i].key=key; target->keys[i].part=part;
    return target->keys[i].bonus=accumulate(target,part,now,r,i16(hit+56));
}
static bool distance(u32 a,int w,u32 hit) {
    if(byte(hit+16)!=2 || byte(hit+110) || word(hit+112)!=a || !(byte(hit+48)&1) || i16(hit+56)<=0 || byte(hit+82)!=12) return false;
    if(!(has(351)||has(352)||has(353)||has(354)||has(355))) return false;
    u32 p=word(hit+12),spec=p?word(p+4972):0;
    if(!spec || word(spec+12)!=a) return false;
    u32 family=word(spec+4),id=word(spec+8);
    return ((w==4 || w==6) && family==42 && id<=5 && byte(p+5584)==1) ||
           (w==10 && family==52 && id<=14 && word(p+5624)==1);
}
typedef struct { u32 a,hit,enemy,part; bool shot,used,charged; int depth; } Zone;
static Zone *scope;
static void strike(int c,bool ranged) {
    u32 a=arg(c,ranged?4:5),hit=arg(c,1),e=arg(c,2),collision=arg(c,3);
    Zone *prev=scope,d={.a=a,.hit=hit,.enemy=e,.shot=ranged,.depth=prev?prev->depth+1:0};
    scope=0;
    if(live(a) && hit && e && collision) { d.part=byte(collision+6); scope=&d; }
    int rc=rm_call_next(c); scope=prev; CHECK(!rc);
}
CB(melee) { strike(c,false); }
CB(shot) { strike(c,true); }
CB(zone) {
    Zone *d=scope;
    if(!d || d->used || d->depth>=16 || arg(c,0)!=d->enemy || arg(c,1)!=d->part) return;
    d->used=true;
    u32 row=rm_call_result(c);
    if(!row) return;
    int w=kind(),pb=has(336)?breakthrough(w,d->hit,d->enemy,d->part):0;
    int cd=d->shot && distance(d->a,w,d->hit)?5:0;
    if(!pb && !cd) return;
    u8 raw[10]; read(row,raw,10);
    for(int i=0;i<3;i++) raw[i]=min(255,raw[i]+pb+(i==2?cd:0));
    u32 p=zone_rows+d->depth*16;
    write(p,raw,10); result(c,p);
}
CB(sharpness) {
    Zone *d=scope; u32 a=arg(c,0);
    if(!d || d->shot || d->charged || d->a!=a || (int)arg(c,1)>=0 || !has(347)) { next(c); return; }
    int cost=sharp[kind()];
    if(!cost) { next(c); return; }
    d->charged=true;
    u32 before=word(a+0x2774);
    next(c);
    if(word(a+0x2774)<before || (!arg(c,2) && (has(85)||has(268)||has(286)||has(303)||has(278)||has(296))))
        call(0x2ad288,a,-cost,1);
}
