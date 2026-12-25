// FS04/FM04 persist the actual result, not the recipe's random seed.
typedef struct { const Plan *plan; const Roll *roll; u32 key; int value,extra; } Sigil;
typedef struct { int n; Sigil list[96]; } Collection;
typedef struct { int n,fx[12],move[M_count]; bool wave,moves; } Bonus;
static const char *const weapons[]={"大剑","片手剑","大锤","长枪","重弩",0,"轻弩","太刀","斩斧","炮枪","弓","双刀","狩猎笛","操虫棍","盾斧",0,"磁斩锤","穿龙棍"};
static int wkind(u32 key) { return (int)(key>>16)-1; }
static Collection box;
static bool bound;
static struct { u32 a,e,mode,key,carrier; bool boost,watch; } last;
static const Plan *plan_for(int id) {
    for(int i=0;i<COUNT(plans);i++) if(plans[i].id==id) return plans+i;
    return 0;
}
static bool fits(Sigil v,u32 key) {
    int k=wkind(key);
    return k>=0 && k<COUNT(weapons) && weapons[k] && (k<16 || (u16)key>=256) &&
        (v.plan->kind==-1 || v.plan->kind==k || (v.roll->skill==94 && k==11));
}
static bool load_sigil(Collection *b,const u8 *p) {
    const Plan *r=plan_for(get16(p));
    if(!r || b->n>=COUNT(b->list) || p[4]<r->low || p[4]>r->high) return false;
    Sigil v={r,0,get32(p+5),p[3],p[4]};
    for(int j=0;j<COUNT(r->roll);j++) {
        const Roll *a=r->roll+j;
        if(a->skill && a->skill==p[2] && v.value>=a->low && v.value<=a->high) { v.roll=a; break; }
    }
    if(!v.roll || (v.key && !fits(v,v.key))) return false;
    int n=0;
    if(v.key) for(int i=0;i<b->n;i++) if(v.key==b->list[i].key) {
        if(++n>=3 || (r->skill && b->list[i].roll->skill==v.roll->skill)) return false;
    }
    b->list[b->n++]=v; return true;
}
// Rolls can differ, but every result of a given plan resolves to the same table entry.
static bool has_plan(u32 key,const Plan *plan,int end) {
    for(int i=0;i<end;i++) if(box.list[i].key==key && box.list[i].plan==plan) return true;
    return false;
}
static Bonus bonuses(u32 key) {
    Bonus t={0};
    if(!key || !bound) return t;
    for(int i=0;i<box.n;i++) {
        Sigil v=box.list[i]; if(v.key!=key) continue;
        t.n++; t.fx[1]+=v.extra;
        if(v.roll->skill==63) t.wave=true;
        else if(v.roll->move) { t.move[v.roll->move]++; t.moves=true; }
        else { CHECK(v.roll->skill<COUNT(t.fx)); t.fx[v.roll->skill]+=v.value; }
    }
    if(t.move[M_reach]) t.fx[1]-=3;
    return t;
}
static u32 stock_weapon(u32 e) {
    u32 w=word(e+332);
    return w<=14 && weapons[w] && byte(e+1236)==w && (half(e+28)&31)==w+7?((w+1)<<16)|half(e+30):0;
}
static u32 query,current,instance,model_info;
static void setup_weapons(void) {
    if(!split) return;
    static const char name[]="mhgu::WeaponRegistryV9";
    model_info=rm_guest_alloc(64);
    if(!model_info) return;
    write(model_info,name,sizeof name);
    u32 d=call(0x7aef68,call(0x7cbdb4,model_info,-1)&0x7fffffff);
    if(d && word(d+4) && word(d+32)==0x394e5057 && word(d+36)) {
        char check[sizeof name]; read(word(d+4),check,sizeof check);
        u32 api=word(d+36); current=word(api+4); instance=word(api+16);
        if(same(name,check,sizeof name) && current && instance) {
            // Relink's guest_call only handles recompiled entries. WPN9 is an optional interpreted service.
            static const u32 adapter[]={0xe92d4010,0xe1a04000,0xe3a00000,0xe12fff34,0xe8bd8010};
            query=rm_guest_alloc(sizeof adapter); if(query) write(query,adapter,sizeof adapter);
        }
    }
    if(query) LOG("Sigil: WPN9 ready"); else LOG("Sigil: WPN9 unavailable");
}
// Do not call WPN9 from combat: guest_exec and guest_call share the guest scratch stack.
static u32 sample(u32 carrier) {
    if(!query) return carrier;
    u32 id=rm_guest_exec(query,current,0,0,0,0,0,0,0);
    if(id<=14) return carrier;
    if(id!=0x10010 && id!=0x10011) return 0;
    if(rm_guest_exec(query,instance,model_info,0,0,0,0,0,0)!=1 || !word(model_info)) return 0;
    u16 model=half(model_info+4); return model>=256?((id-0xffff)<<16)|model:0;
}
static u32 weapon(Hunter h) {
    if(!h.e) return 0;
    u32 w=stock_weapon(h.e);
    if(!query) return w;
    return last.a==h.actor && last.e==h.e && last.carrier==w && last.mode==word(global(0x188ca48)+28)?last.key:0;
}
static bool alive(u32 a,u32 vt) {
    u32 q=global(0x188ad90);
    return a && q && byte(q+80)==2 && word(a)==base+vt && i16(a+5078)>0 && !(byte(a+5068)&4);
}
static Bonus equipped(u32 a,int w) {
    if(bound && box.n) {
        Hunter h=hunter();
        if(h.e && h.actor==a && word(h.e+332)==(u32)w && alive(a,w==13?0x1750450:0x1750d20)) return bonuses(weapon(h));
    }
    return (Bonus){0};
}
static bool triple(u32 a) { return real(a+13096)>0 && real(a+13100)>0 && real(a+13104)>0; }
static u32 returning;
CB(extract_clear) {
    if(returning && arg(c,0)==returning) write(returning+13096,(float[]){1,1,1},12);
}
CB(extract) {
    u32 a=arg(c,0); Bonus t=equipped(a,13);
    if(!t.fx[7] && !t.fx[9]) { next(c); return; }
    int color=byte(a+13136);
    if(color<1 || color>7) { next(c); return; }
    if(color<=4 && triple(a)) {
        float timers[3]; read(a+13096,timers,12); next(c);
        if(t.fx[9] && triple(a)) write(a+13096,timers,12);
        return;
    }
    u32 prev=returning; returning=color<=4 && t.fx[7]?a:0;
    int rc=rm_call_next(c); returning=prev; CHECK(!rc);
    if(t.fx[9] && !byte(a+13136) && triple(a)) {
        float d=real(a+13096)*1.5f; write(a+13096,(float[]){d,d,d},12);
    }
}
static void charge_bottle(u32 a) {
    if(equipped(a,14).fx[6] && byte(a+11138)<byte(a+11140)) call(0x2ad4f4,a,1);
}
CB(shell) {
    u32 p=arg(c,0),spec=word(p+4972),h=p+5032;
    if(!spec || word(spec+4)!=67 || !byte(spec+17) || byte(h+5)!=1 || word(h+12)!=p || byte(h+16)!=2 || byte(h+110)) return;
    u32 mode=word(spec+8),a=word(spec+12);
    if(mode>27 || word(h+112)!=a) return;
    Bonus t=equipped(a,14);
    if(t.fx[10]) putf(h+20,real(h+20)*1.5f);
    p=h+(mode<=3?56:80);
    if(t.fx[11] && i16(p)>0) put16(p,min(32767,i16(p)*13/10));
}
CB(sigil_guard) {
    u32 fx=arg(c,3);
    if(!bound || (fx!=171 && fx!=334) || rm_call_result(c)) return;
    Hunter h=hunter();
    if(h.e && h.e==arg(c,2) && byte(h.e+1236)==8 && bonuses(stock_weapon(h.e)).move[M_guard]) result(c,1);
}
static void plus(u32 h,int off,int n,int cap) {
    int v=i16(h+off);
    if(n>0 && v<cap) { put16(h+off,min(cap,v+n)); put(h+932+(off-820)*2,1); }
}
CB(sigil_stats) {
    if(!bound || !box.n) return;
    Hunter x=hunter(); u32 h=arg(c,0);
    if(!x.e || h!=x.e+4) return;
    Bonus t=bonuses(weapon(x)); if(!t.n) return;
    plus(h,826,t.fx[1],1600); plus(h,828,t.fx[4],100); plus(h,838,t.fx[5],2000);
    if(t.fx[8] && alive(x.actor,0x1750450) && triple(x.actor)) {
        plus(h,826,i16(h+826)/10,1600); plus(h,838,i16(h+838)/10,2000);
    }
    for(int i=830;i<=832;i+=2) {
        int e=half(h+i); if(e>=1 && e<=9 && i16(h+i+4)>0) plus(h,i+4,t.fx[e<=5?2:3],128);
    }
}
