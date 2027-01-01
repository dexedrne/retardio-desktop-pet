// Extra clips run on the same 24 joints as the baked animation tracks.
// Local axes are X across the shoulders, -Y forward and Z up.
enum { HOEDOWN=CLIPS, ROBOT, DISCO, BARN_SPIN, KICK, SWING, END_DANCES };

// Smooth periodic oscillator, in turns. No libm dependency in the Windows DLL.
static float wave(float phase){
    phase-=(int)phase;
    if(phase<0) phase+=1;
    float x=phase*4-2;
    float y=x*((x<0?-x:x)-2);
    return y*(.775f+.225f*(y<0?-y:y));
}

static float ease(float x){
    x=high(0,low(1,x));
    return x*x*(3-2*x);
}

// Compose a world-space rotation around the first joint's current pivot.
// Apply distal joints first so elbows follow shoulders and knees follow hips.
static void rotateBones(int bone,int count,float x,float z,int u,int v,float c,float s){
    float *p=bent+12*bone;
    float a=p[u]*x+p[u+2]*z+p[u+3], b=p[v]*x+p[v+2]*z+p[v+3];
    for(int i=0;i<count;i++,p+=12){
        for(int k=0;k<4;k++){
            float l=p[u+k],r=p[v+k];
            p[u+k]=l*c-r*s;
            p[v+k]=l*s+r*c;
        }
        p[u+3]+=a-a*c+b*s;
        p[v+3]+=b-a*s-b*c;
    }
}

static void turnBones(int bone,int count,float x,float z,int u,int v,float turns){
    rotateBones(bone,count,x,z,u,v,wave(turns+.25f),wave(turns));
}

// Two-link leg solve. Each ankle has its own floor target while the hips sway.
static void stepFoot(int leg,float side,float dx,float dy,float lift,float dip){
    float dz=.72f-dip-lift;
    float flat=__builtin_sqrtf(dy*dy+dz*dz);
    float reach=__builtin_sqrtf(dx*dx+flat*flat);
    float c=low(1,reach/.72f),s=__builtin_sqrtf(1-c*c);
    float hip=side*.09f;
    rotateBones(leg+1,3,side*.12f,.44f,4,8,2*c*c-1,2*s*c);
    rotateBones(leg,4,hip,.80f,4,8,(dz*c+dy*s)/flat,(dy*c-dz*s)/flat);
    rotateBones(leg,4,hip,.80f,0,8,flat/reach,dx/reach);
    // Keep the soles level, rotating each foot about its ankle.
    for(int j=leg+2;j<leg+4;j++){
        float *p=bent+j*12;
        for(int i=0;i<3;i++,p+=4){
            p[3]+=(p[0]-(i==0))*side*.13f+(p[2]-(i==2))*.08f;
            p[0]=i==0; p[1]=i==1; p[2]=i==2;
        }
    }
}

static void dancePose(int clip,float time){
    // Sixteen counts in eight seconds. The second half changes the accents.
    float beat=time*2, sway=wave(beat*.5f), bounce=.5f+.5f*wave(beat+.25f);
    float accent=wave(beat*.25f), change=wave(beat*.125f);
    float reply=ease(.5f-2*wave(beat/16));
    float snap=ease((sway+.35f)/.7f)*2-1;
    float shift=.085f*sway, dip=.04f+.08f*bounce, lean=.024f*sway, twist=.04f*accent;
    if(clip==ROBOT){ shift=.065f*snap; lean=.027f*snap; twist=.06f*(ease(.5f+2*accent)*2-1); }
    if(clip==DISCO){ shift=.12f*accent; lean=-.034f*accent; twist=.055f*sway; }
    if(clip==BARN_SPIN){
        float bar=beat*.25f; bar-=(int)bar;
        float spin=ease((bar-.48f)*2);
        twist=((int)beat/4%2)?-spin:spin; shift*=1-spin; lean*=.55f;
    }
    if(clip==KICK){ dip=.065f+.12f*bounce; lean=-.04f*sway; }
    if(clip==SWING){ shift=-.14f*sway; lean=-.045f*sway; twist=.065f*wave(beat); }
    for(int j=0;j<24;j++){
        float *p=bent+12*j;
        for(int i=0;i<12;i++) p[i]=(i==0||i==5||i==10)?1:0;
        p[3]=shift; p[11]=-dip;
    }
    for(int i=0;i<2;i++){
        int arm=i?21:13;
        float side=i?-1:1, up=high(0,side*sway), lift=.06f*up;
        float out=side*.06f, forward=0, raise=0, reach=0, curl=0, elbow=0;
        switch(clip){
        case HOEDOWN:
            lift=.34f*up; forward=-.16f*up; out+=side*.13f*up;
            raise=.05f+.13f*high(0,-side*sway);
            curl=-.21f+.05f*accent; elbow=.075f*side*change;
            break;
        case ROBOT:
            lift=.11f*high(0,-side*snap); out+=side*.045f*snap;
            raise=.13f+.06f*snap*side; reach=-.08f;
            elbow=side*.2f*(ease(.5f+2*side*accent)*2-1);
            break;
        case DISCO: {
            float point=ease(.5f+side*accent);
            raise=-.05f+point*(.30f+.025f*sway);
            reach=-.06f*(1-point); elbow=side*.052f*point;
            curl=-.19f*(1-point); lift=.10f*high(0,-side*accent);
            break;
        }
        case BARN_SPIN:
            lift=.23f*up; forward=.18f*up; out+=side*.12f*up;
            raise=.14f+.055f*side*change; curl=-.11f+.09f*accent;
            elbow=.05f*side*accent;
            break;
        case KICK:
            lift=.43f*up; forward=-.45f*up; out+=side*.23f*up;
            raise=.025f+.11f*up; reach=.09f*side*sway;
            curl=-.16f+.08f*side*sway;
            break;
        case SWING:
            out+=side*.10f; lift=.05f*high(0,-side*sway);
            raise=-.055f+side*.17f*sway; reach=-.09f-.055f*side*change;
            curl=-.04f; elbow=.035f*sway;
            break;
        }
        // Answer the opening phrase with a change of direction or level.
        switch(clip){
        case HOEDOWN: forward+=reply*.41f*up; raise+=reply*.075f; break;
        case ROBOT: reach-=reply*.16f*up; elbow*=1-2*reply; break;
        case DISCO: raise+=reply*.18f*(1-ease(.5f+side*accent)); break;
        case BARN_SPIN: raise+=reply*.12f*bounce; break;
        case KICK: out+=reply*side*.22f*up; forward+=reply*.25f*up; break;
        case SWING: raise+=reply*.07f; curl-=reply*.12f*bounce; break;
        }
        stepFoot(i?5:1,side,out-shift,forward,lift,dip);
        turnBones(arm+1,2,side*.235f,.85f,4,8,curl);
        turnBones(arm+1,2,side*.235f,.85f,0,8,elbow);
        turnBones(arm,3,side*.14f,1.05f,4,8,reach);
        turnBones(arm,3,side*.14f,1.05f,0,8,side*raise);
    }
    turnBones(16,4,0,1.10f,4,8,-.012f+.017f*wave(beat+.14f));
    turnBones(9,15,0,.86f,0,8,lean);
    turnBones(0,24,0,.80f,0,4,twist);
}
