static bool live(u32 a) {
    if(!own(a) || i16(a+5078)<=0 || (byte(a+5068)&4)) return false;
    u32 q=global(0x188ad90);
    return q && byte(q+80)==2;
}
static int kind(void) { return byte(s.h.e+1236); }
static double clock_time(void) {
    u32 clock=global(0x2126764),q=global(0x188ad90);
    double fps=clock?real(clock+56):60;
    if(!(fps>=1 && fps<=240)) fps=60;
    return -(double)word(q+28)/fps;
}
static bool drawn(u32 a) { return byte(a+10057)&1; }
static int wolf(u32 a) {
    if((has(337)||has(338)) && real(a+0x13e4)==150 && !call(0x2a3dc4,a)) return has(338)?2:1;
    return 0;
}
static const u8 sharp[256]={5,1,3,2,[7]=2,2,2,[11]=1,3,2,2};
static const u8 gain[256]={30,40,[3]=40,[7]=20,30,40,[14]=40};
static const u8 chains[256][3]={
    {7,21,15},{20,46,10},{8,28,15},{13,36,12},{28,76,13},[6]={36,98,11},
    {14,38,12},{13,36,12},{13,36,12},{16,48,12},{16,38,11},{11,32,14},{14,38,12},{13,36,12}
};
static int chain(void) {
    if(!has(346) || !s.hits || clock_time()>=s.until_hit || s.weapon!=kind()) return 0;
    const u8 *v=chains[s.weapon];
    return s.hits>=v[1]?2:s.hits>=v[0]?1:0;
}
CB(attack) {
    u32 h=arg(c,0);
    if(!active(h) || !live(s.h.actor)) return;
    int raw=i16(h+826),w=kind();
    if(raw<=0) return;
    if(s.stacks && has(341)) raw+=gain[w]*min(5,s.stacks)+gain[w]*max(0,s.stacks-5)/2;
    if(has(347) && sharp[w]) raw+=100;
    if(has(348)) {
        int rate=i16(h+828)+30;
        raw+=(int)__builtin_sqrt(9.0*max(0,rate-100));
        put16(h+828,min(100,rate));
    }
    if(has(342) && drawn(s.h.actor)) raw=raw*6/5;
    put16(h+826,min(32767,raw));
}
CB(stamina) {
    u32 a=arg(c,0);
    if(!own(a)) { next(c); return; }
    if(!live(a)) { s.hits=s.stacks=0; s.draw=-1; next(c); return; }
    if(!has(342)) { s.draw=-1; next(c); return; }
    int draw=drawn(a);
    float dash=real(a+0x2904),before=real(a+0x13e0);
    if(draw!=s.draw) { s.draw=draw; call(0x26fc24,s.h.e); }
    next(c);
    float now=real(a+0x2904);
    if(dash>0) {
        if(now>0 && now<dash && !(kind()==11 && call(word(word(a)+0x4c4)-base,a)==1))
            putf(a+0x2904,2*now>dash?2*now-dash:0);
    } else if(draw && now<=0 && !call(0x2a3dc4,a)) {
        float after=real(a+0x13e0),v=(before<after?before:after)-real(a+28);
        putf(a+0x13e0,v>0?v:0);
    }
}
CB(critical) {
    u32 a=arg(c,4),hit=arg(c,1);
    if(!live(a) || !(byte(hit+50)&2)) { next(c); return; }
    int w=wolf(a),m=chain();
    if(!w && !m) { next(c); return; }
    int rate=i16(hit+144);
    u32 out=arg(c,5);
    put16(hit+144,rate+(w?50:0)+(m==2?50:m==1?35:0));
    int rc=rm_call_next(c); put16(hit+144,rate); CHECK(!rc);
    if(out && byte(hit+84)==2) putf(out,real(out)+(w==2?0.1:0)+(m==2?0.15:m==1?0.10:0));
}
CB(wolf_rank) {
    u32 a=arg(c,0);
    if(live(a)) {
        u32 n=wolf(a);
        if(n>(u32)rm_call_result(c)) result(c,n);
    }
}
static int queued(u32 p) {
    int16_t n[8]; read(p+0x488,n,sizeof n);
    int sum=0;
    for(int i=0;i<8;i++) sum+=n[i];
    return sum;
}
CB(damage) {
    u32 a=s.h.actor,hit=arg(c,1),enemy=arg(c,2);
    if(!s.number || !(has(343)||has(344)||has(346)) || !live(a) || byte(hit+109)!=1) { next(c); return; }
    u32 owner=!byte(hit+16)?word(hit+12):!byte(hit+110)?word(hit+112):0;
    u32 status=word(enemy+0x1428);
    if(owner!=a || !status || s.busy) { next(c); return; }
    int hp=word(status+0x370),old=queued(status);
    s.busy=true; int rc=rm_call_next(c); s.busy=false; CHECK(!rc);
    if(hp<0 || status!=word(enemy+0x1428) || !live(a)) return;
    int dmg=min(hp-max(0,old),queued(status)-old);
    if(dmg<=0) return;
    int w=kind();
    if(has(346) && chains[w][2]) {
        double now=clock_time();
        if(now>=s.until_hit || s.weapon!=w) s.hits=0;
        s.hits++; s.until_hit=now+chains[w][2]; s.weapon=w;
    }
    bool high=has(344);
    if(!high && !has(343)) return;
    u32 roll;
    do { roll=call(0x27c8f8); } while(roll>=65500);
    if(roll%100>=(high?40u:20u)) return;
    int heal=min(i16(a+5080)-i16(a+5078),min(high?30:20,max(1,dmg*(high?15:10)/100)));
    if(heal>0) call(0x2a451c,a,heal,0);
}
CB(contact) {
    u32 hit=arg(c,1),a=arg(c,2);
    if(!live(a) || !has(341)) { next(c); return; }
    int via=byte(hit+16);
    u32 owner=via==1?word(hit+12):via && via!=3 && byte(hit+110)==1?word(hit+112):0;
    int ring=byte(a+12776);
    u64 key=owner?((u64)owner<<16)|half(hit+52):0;
    next(c);
    if(byte(a+12776)!=ring && byte(a+12768)) s.contact=key;
}
// Full guard changes direction only. Both contact and settlement recheck the cone.
static u32 resolve_guard(int c) {
    u32 a=arg(c,0),p=a+12820;
    if(!own(a) || !has(334) || (byte(p)&0x40)) next(c);
    else {
        put8(p,byte(p)|0x40);
        int rc=rm_call_next(c);
        put8(p,byte(p)&~0x40);
        CHECK(!rc);
    }
    return rm_call_result(c);
}
static int *checking;
CB(manual) {
    if(checking && arg(c,0)==s.h.actor && arg(c,2)==16 && !arg(c,3)) *checking=rm_call_result(c)!=0;
}
CB(direction) {
    int *prev=checking,pressed=-1;
    checking=s.guard && s.guard->testing && own(arg(c,0))?&pressed:0;
    u32 ok=resolve_guard(c);
    if(checking && !pressed && ok) s.guard->automatic=true;
    checking=prev;
}
CB(guard) {
    if(block(c)) return;
    Guard *g=s.guard;
    if(!g || !own(arg(c,0))) { if(resolve_guard(c)==1) charge_bottle(arg(c,0)); return; }
    g->testing=true; g->automatic=false;
    u32 ok=resolve_guard(c);
    g->testing=false;
    if(ok==1) charge_bottle(arg(c,0));
    if(ok==1 && !g->automatic) g->ok=true;
}
CB(launch) {
    if(s.guard && own(arg(c,0))) switch(arg(c,2)) {
    case 4: case 6: case 25: case 64: case 65: case 67: case 98: case 117: case 141: s.guard->launch=true;
    }
}
CB(settle) {
    u32 a=arg(c,0);
    if(!live(a) || !has(341) || !s.contact || !byte(a+12768)) { next(c); return; }
    u64 key=s.contact;
    Guard *prev=s.guard,g={0};
    s.guard=&g; s.contact=0;
    int rc=rm_call_next(c); s.guard=prev; CHECK(!rc);
    if(g.ok && gain[kind()]) {
        for(int i=0;i<COUNT(s.contacts);i++) if(s.contacts[i]==key) return;
        s.contacts[s.cursor]=key; s.cursor=(s.cursor+1)%COUNT(s.contacts);
        double now=clock_time();
        if((s.until_guard && now<s.until_guard) || s.stacks==10) return;
        s.stacks++; s.until_guard=now+1;
    } else if(g.launch && s.stacks) { s.stacks=0; s.until_guard=0; }
    else return;
    call(0x26fc24,s.h.e);
}
