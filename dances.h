// Extra clips run on the same 24 joints as the baked animation tracks.
// Local axes are X across the shoulders, -Y forward and Z up.
enum { HOEDOWN=CLIPS, ROBOT, DISCO, BARN_SPIN, SHUFFLE, SWING,
       FREEZE, ROLL, GLIDE, VICTORY, END_DANCES };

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

static float dancePose(int clip,float time){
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
    float hop=0, lock=ease(.5f+2*accent)*2-1;
    float pump=wave(beat), jump=high(0,-wave(beat*.5f+.25f));
    if(clip==SHUFFLE){
        shift=.12f*accent; dip=.05f+.095f*bounce;
        twist=.07f*snap; lean=.026f*wave(beat*.5f+.12f);
    }
    if(clip==FREEZE){
        shift=.125f*lock; lean=.060f*lock; twist=.04f*lock;
        dip=.10f+.10f*(1-lock*lock)+.028f*bounce;
    }
    if(clip==ROLL){
        shift=.11f*accent; lean=.038f*accent; twist=.045f*sway; dip=.08f+.085f*bounce;
    }
    if(clip==GLIDE){
        twist=.19f*(1-2*reply); shift=.17f*change; lean=-.012f*sway; dip=.045f+.024f*bounce;
    }
    if(clip==VICTORY){
        shift=.08f*accent; dip=.045f+.16f*high(0,wave(beat*.5f+.125f));
        lean=.035f*accent; twist=.06f*sway; hop=.23f*jump;
    }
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
        case SHUFFLE: {
            // Quick heel switches with a double shoulder hit on the return.
            float cross=side*wave(beat*.5f+.25f);
            lift=.13f*up; forward=.18f*cross;
            out=side*(.055f-.115f*up)+shift;
            reach=-.04f+.12f*side*sway;
            raise=.06f+.07f*high(0,-side*snap)+reply*.055f*pump;
            curl=-.18f+.045f*side*accent;
            break;
        }
        case FREEZE: {
            float point=.5f+.5f*side*lock;
            out=side*.18f; lift=.075f*(1-point)*bounce;
            raise=.172f*point+.155f*(1-point)+reply*.035f*point;
            reach=-.015f-.055f*(1-point);
            elbow=side*.354f*(1-point);
            curl=-.055f*(1-point);
            break;
        }
        case ROLL: {
            // Stagger the forearms half a turn apart, then reverse the roll.
            float wheel=side*wave(beat+.25f);
            raise=-.038f+.065f*wheel;
            reach=-.25f+.054f*side*pump*(1-2*reply);
            elbow=-side*.205f; curl=-.075f+.05f*wheel;
            lift=.09f*high(0,-side*accent); out+=side*.07f;
            break;
        }
        case GLIDE:
            forward=.245f*side*wave(beat*.5f+.25f);
            lift=.09f*up; out=shift+side*.015f;
            raise=.018f; reach=.12f*side*wave(beat*.5f+.25f);
            curl=-.08f-.035f*up; elbow=.045f*side;
            break;
        case VICTORY:
            out=side*(.06f+.16f*jump);
            lift=(.14f+.09f*side*accent)*jump; forward=.23f*jump;
            raise=.015f+.235f*ease(jump*1.7f)+reply*.04f*side*sway;
            curl=-.17f*(1-jump); elbow=side*.045f*bounce;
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
        case SWING: raise+=reply*.07f; curl-=reply*.12f*bounce; break;
        }
        stepFoot(i?5:1,side,out-shift,forward,lift,dip);
        turnBones(arm+1,2,side*.235f,.85f,4,8,curl);
        turnBones(arm+1,2,side*.235f,.85f,0,8,elbow);
        turnBones(arm,3,side*.14f,1.05f,4,8,reach);
        turnBones(arm,3,side*.14f,1.05f,0,8,side*raise);
    }
    if(clip==FREEZE) turnBones(16,4,0,1.10f,4,8,-.045f*lock*lock);
    turnBones(16,4,0,1.10f,4,8,-.012f+.017f*wave(beat+.14f));
    turnBones(9,15,0,.86f,0,8,lean);
    turnBones(0,24,0,.80f,0,4,twist);
    return hop;
}
