// SnS 63/1, derived from the MIT sword-shield-extreme parameters. Use the local GU HTS.
typedef struct { u32 hit,owner,area; double x,y,z,dx,dz,reach,age; } Wave;
static Wave line,ring;
static u32 wave_key,head,top;
static void clear_wave(Wave *w) {
    if(!w->owner) return;
    put8(w->hit+5,0);
    if(w==&ring) { put8(w->hit+261,0); put(w->hit+388,0); }
    call(0x1688c8,w->hit); w->owner=0;
}
static u32 swordsman(void) {
    Hunter h=hunter();
    return h.e && stock_weapon(h.e)==wave_key && alive(h.actor,0x174a354)?h.actor:0;
}
static void flash(u32 a,Wave *w,u16 yaw) {
    u32 m=global(0x188a0d4),bank=word(a+13068);
    if(!m || !bank || !global(0x2126f48)) return;
    u32 id=word(bank+4); if(id>=word(m+92)) return;
    u32 unit=call(0x3288c4,416,16); if(!unit) return;
    call(0x328900,unit); u32 p=unit+128;
    put(p+4,0x4000001a); put(p+12,1); put16(p+70,0x403);
    write(p+32,(float[]){0,yaw*(180./32768),0},12);
    write(p+48,(float[]){.6,.6,.6},12);
    write(p+176,(float[]){w->x+100*w->dx,w->y,w->z+100*w->dz},12);
    if(!call(0x3267d0,m,unit,id,1,840,0)) call(word(word(unit)+4)-base,unit);
}
CB(expand_hit) {
    if(!move_key && !wave_key) return;
    u32 b=arg(c,0); int n=rm_call_result(c); if(!b) return;
    expand(b,n);
    if(!wave_key || byte(b+16)) return;
    u32 g=word(b+136);
    Wave *w=!g && n==1?&line:g>=10 && g<=12 && n==4?&ring:0;
    if(!w || w->owner) return;
    u32 a=swordsman(); if(!a || word(b+12)!=a || half(a+9478)!=16) return;
    u32 act=half(a+9482);
    if(w==&line) { if(act!=15 || half(a+1204)!=0x569) return; }
    else {
        if(act!=g+33 || word(a+12716)!=1) return;
        w->reach=(((int[]){175,200,300})[g-10]*1.4142135623730951+125)*1.15;
    }
    u32 hts=word(b+132); if(!hts || hts!=word(a+12700)) return;
    u32 src=call(0x2a8a88,a,1); if(!src) return;
    if(!w->hit) { w->hit=rm_guest_alloc(w==&line?256:448); CHECK(w->hit); }
    u32 h=w->hit,row=h+192;
    u8 raw[56]; read(src,raw,56); write(row,raw,56);
    put(row,34<<16); put16(row+4,16); put8(row+32,0); put8(row+37,0);
    call(0x1687a8,h); call(0x168960,h,0,a,row,hts,g,15,1);
    w->owner=a; w->area=byte(a+4180); w->age=0;
    put(h+48,0x0a000c28); call(0x2b76cc,a,h,row,(byte(a+10057)&8)?23:7);
    put16(h+80,half(h+80)/2); put8(h+86,byte(h+86)/2); put8(h+89,byte(h+89)/2);
    w->x=real(a+64); w->y=real(a+68)+100; w->z=real(a+72);
    if(w==&line) { u16 yaw=half(a+4076); w->dx=sine(yaw); w->dz=sine(yaw+16384); flash(a,w,yaw); }
}
static void submit(Wave *w,u32 a,u32 m,double dt) {
    if(!w->owner) return;
    if(a!=w->owner || byte(a+4180)!=w->area || w->age>=34) { clear_wave(w); return; }
    if(!(dt>0)) return;
    double age=w->age; w->age+=dt;
    u32 h=w->hit,shape=h+192,slot=word(m+10288); if(slot>(w==&line?63u:56u)) return;
    put(h+28,slot);
    if(w==&line) {
        double d=(int)(age/2)*10;
        write(shape,(float[]){w->x+d*w->dx,w->y,w->z+d*w->dz,0,0,0,0,0,200},36); call(0x1706a8,m,1,shape);
    } else {
        double r=w->reach*(.10+.78*(age<30?age/30:1)),x=w->x,z=w->z+r;
        for(int i=1;i<=8;i++) {
            double nx=w->x+r*sine(i*8192),nz=w->z+r*sine(i*8192+16384);
            write(shape,(float[]){x,w->y,z,0,nx,w->y,nz,0,w->reach*.12},36); call(0x1706a8,m,2,shape);
            x=nx; z=nz;
        }
        u8 copy[184]; read(h,copy,184); write(h+256,copy,184); put(h+284,slot+4); call(0x1696e4,h+256);
    }
    call(0x1696e4,h);
}
CB(waves) {
    if(!line.owner && !ring.owner) return;
    u32 m=arg(c,0),clock=global(0x2126764); if(!clock || m!=global(0x1857830)) return;
    u32 a=swordsman(); float dt=real(clock+104); head=word(m+8224);
    submit(&line,a,m,dt); submit(&ring,a,m,dt); top=word(m+8224);
}
CB(unlink_waves) {
    if(!top) return;
    u32 p=arg(c,0)+8224; if(top!=head && word(p)==top) put(p,head); top=0;
}
