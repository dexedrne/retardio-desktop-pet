// One pet per process. The client owns the rig and the 448-square BGRA output.
#ifdef _WIN32
#define API __declspec(dllexport)
int _fltused;
#else
#define API
#endif
typedef unsigned int U;
typedef struct { float x,y,z,u,v,w[4]; unsigned char joint[4]; } Vertex;
typedef struct { float x,y,z; } Point;
enum { N=448, MAXV=60000, STRIDE=24*12 };
enum { IDLE, WALK, WAVE, DANCE, CHEER, HANG, FALL, LAND, RUN, CLIPS };
static Point screen[MAXV];
static float depth[N*N], pose[STRIDE], startPose[STRIDE], elapsed, yaw;
static int last=-1, eyes, yellow;
static const U *rig;
// Older rigs store spine and arms before legs. Normalize the joint order for
// procedural motion while keeping the matching mesh and baked tracks paired.
static int joint[24],track[24];
static float low(float a,float b){return a<b?a:b;}
static float high(float a,float b){return a>b?a:b;}
static int bounded(int a,int max){return a<0?0:a>max?max:a;}

#ifdef RETARDIO_GL
#define GL_GLEXT_PROTOTYPES
#include <EGL/egl.h>
#include <GL/gl.h>
static EGLDisplay display;
static EGLContext context;
static EGLSurface surface;
static int ready, refresh, eyeLocation, colorLocation;

static int shader(GLuint program, GLenum type, const char *source){
    GLuint sh=glCreateShader(type);
    glShaderSource(sh,1,&source,0);
    glCompileShader(sh);
    GLint ok;
    glGetShaderiv(sh,GL_COMPILE_STATUS,&ok);
    glAttachShader(program,sh);
    glDeleteShader(sh);
    return ok;
}

static int setupGL(void){
    display=eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLConfig config;
    EGLint count;
    const EGLint attrs[]={EGL_SURFACE_TYPE,EGL_PBUFFER_BIT,EGL_RENDERABLE_TYPE,EGL_OPENGL_BIT,
        EGL_RED_SIZE,8,EGL_GREEN_SIZE,8,EGL_BLUE_SIZE,8,EGL_ALPHA_SIZE,8,EGL_DEPTH_SIZE,24,EGL_NONE};
    const EGLint size[]={EGL_WIDTH,N,EGL_HEIGHT,N,EGL_NONE};
    if(!eglInitialize(display,0,0) || !eglBindAPI(EGL_OPENGL_API) ||
       !eglChooseConfig(display,attrs,&config,1,&count) || !count) return 0;
    surface=eglCreatePbufferSurface(display,config,size);
    context=eglCreateContext(display,config,EGL_NO_CONTEXT,0);
    if(!surface || !context || !eglMakeCurrent(display,surface,surface,context)) return 0;
    GLuint p=glCreateProgram();
    int ok=shader(p,GL_VERTEX_SHADER,
        "#version 120\n varying vec3 pos; varying vec2 uv;"
        "void main(){ pos=gl_MultiTexCoord1.xyz; uv=gl_MultiTexCoord0.xy;"
        "gl_Position=vec4(gl_Vertex.xy/224.-1.,-gl_Vertex.z*.3,1.); }")
        && shader(p,GL_FRAGMENT_SHADER,
        "#version 120\n varying vec3 pos; varying vec2 uv; uniform sampler2D skin; uniform int blink; uniform float gold;"
        "void main(){vec3 rgb=texture2D(skin,uv).rgb;"
        "if(blink>0 && pos.y<-.13 && pos.z>1.16){"
        "float x=pos.x*610.+224.;float y=444.-610.*(pos.z-1.02);"
        "float w=x-(x<224.?163.:301.)+gold*7.;float h=y-(x<224.?276.:265.)-gold*10.;"
        "float lid=(blink==1?-9.:11.)-w*w*.007;"
        "if(abs(w)<44. && abs(h)<38.){"
        "if(blink==2 || h<lid+4.)rgb=mix(vec3(.973,.784,.624),vec3(.98,.82,.65),gold);"
        "if(abs(w)<34. && abs(h-lid)<4.)rgb=vec3(.09,.07,.08);}}"
        "gl_FragColor=vec4(rgb,1.);}");
    glLinkProgram(p);
    GLint linked;
    glGetProgramiv(p,GL_LINK_STATUS,&linked);
    if(ok && linked){
        glUseProgram(p);
        eyeLocation=glGetUniformLocation(p,"blink");
        colorLocation=glGetUniformLocation(p,"gold");
        glEnable(GL_DEPTH_TEST);
        glEnableClientState(GL_VERTEX_ARRAY);
        glVertexPointer(3,GL_FLOAT,0,screen);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    }
    eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    return ok && linked;
}

static int renderGL(U *out,const Vertex *v,const U *idx,const U *tex){
    if(!ready) ready=setupGL()?1:-1;
    if(ready<0 || !eglMakeCurrent(display,surface,surface,context)) return 0;
    if(refresh){
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,1024,1024,0,GL_BGRA,GL_UNSIGNED_BYTE,tex);
        glClientActiveTexture(GL_TEXTURE0);
        glEnableClientState(GL_TEXTURE_COORD_ARRAY);
        glTexCoordPointer(2,GL_FLOAT,sizeof(Vertex),&v->u);
        glClientActiveTexture(GL_TEXTURE1);
        glEnableClientState(GL_TEXTURE_COORD_ARRAY);
        glTexCoordPointer(3,GL_FLOAT,sizeof(Vertex),v);
        refresh=0;
    }
    glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
    glUniform1i(eyeLocation,eyes);
    glUniform1f(colorLocation,(float)yellow);
    glDrawElements(GL_TRIANGLES,rig[1],GL_UNSIGNED_INT,idx);
    glReadPixels(0,0,N,N,GL_BGRA,GL_UNSIGNED_BYTE,out);
    int ok=glGetError()==GL_NO_ERROR;
    eglMakeCurrent(display,EGL_NO_SURFACE,EGL_NO_SURFACE,EGL_NO_CONTEXT);
    if(!ok) ready=-1;
    return ok;
}
#endif

// Angular impulses are in thousands of screen pixels per second. Keep the
// secondary joint motion separate from the authored clips and their blending.
static float roll,spin,limb[4],rate[4],bent[STRIDE];

API void kickRig(float dx,float dy){
    if(dx==0 && dy==0){
        roll=spin=0;
        for(int i=0;i<4;i++) limb[i]=rate[i]=0;
        return;
    }
    // A diagonal flick should add to the spin, not cancel it out.
    float vertical=dy<0?-dy:dy;
    spin=high(-19,low(19,spin+3.8f*dx+2.1f*vertical*((dx==0?spin:dx)<0?-1:1)));
    for(int i=0;i<4;i++){
        float side=(i&1)?-1:1;
        float kick=i<2 ? -5*dx+side*4*dy : -3*dx-side*3*dy;
        rate[i]=high(-17,low(17,rate[i]+kick));
    }
}

#include "dances.h"

// Half-angle tangent for the damped ragdoll springs.
static void swing(int bone,int count,float x,float z,float half,int axis){
    float c=(1-half*half)/(1+half*half),s=2*half/(1+half*half);
    rotateBones(bone,count,x,z,axis,8,c,s);
}

static const float *ragdoll(float dt,int clip){
    dt=low(dt,.05f);
    if(clip==FALL){
        roll+=spin*dt;
        spin*=1-.42f*dt;
        if(roll>3.141593f) roll-=6.283186f;
        if(roll< -3.141593f) roll+=6.283186f;
    }else{
        spin=0;
        roll*=1-12*dt;
        if(roll*roll<.00001f) roll=0;
    }
    int active=0;
    for(int i=0;i<4;i++){
        float k=80+21*i;
        rate[i]-=(k*limb[i]+7*rate[i])*dt;
        limb[i]=high(-.78f,low(.78f,limb[i]+rate[i]*dt));
        if(limb[i]*limb[i]+rate[i]*rate[i]>.00001f) active=1;
    }
    if(!active) return pose;
    for(int i=0;i<STRIDE;i++) bent[i]=pose[i];
    for(int i=0;i<2;i++){
        float side=i?-1:1;
        swing(13+8*i,3,side*.14f,1.05f,limb[i]*.52f,0);
        swing(14+8*i,2,side*.23f,.84f,-limb[i]*.36f,4);
        swing(1+4*i,4,side*.09f,.82f,limb[2+i]*.34f,0);
        swing(2+4*i,3,side*.13f,.40f,-limb[2+i]*limb[2+i]*.65f,4);
    }
    return bent;
}

API int bindRig(const U *data, int bytes, int isYellow){
    rig=0;
    if(bytes<44 || !data[0] || data[0]>MAXV || data[1]>300000 || data[1]%3) return 0;
    U frames=0;
    for(int i=0;i<CLIPS;i++){
        if(!data[i+2] || data[i+2]>1000) return 0;
        frames+=data[i+2];
    }
    const U *verts=data+11;
    if((11+10*data[0]+data[1]+frames*STRIDE+1024*1024)*4!=(U)bytes) return 0;
    const Vertex *mesh=(const Vertex*)verts;
    int head5=0,head17=0;
    for(U i=0;i<data[0];i++){
        for(int j=0;j<4;j++){
            int id=mesh[i].joint[j];
            if(id>=24) return 0;
            if(mesh[i].z>1.16f && mesh[i].w[j]>.5f){
                head5+=id==5;
                head17+=id==17;
            }
        }
    }
    static const int legacy[24]={0,9,10,11,16,17,18,19,12,13,14,15,20,21,22,23,1,2,3,4,5,6,7,8};
    for(int i=0;i<24;i++){
        joint[i]=head5>head17?legacy[i]:i;
        track[joint[i]]=i;
    }
    for(U i=0;i<data[1];i++) if(verts[10*data[0]+i]>=data[0]) return 0;
#ifdef RETARDIO_GL
    refresh=1;
#endif
    kickRig(0,0);
    rig=data; last=-1; yaw=0; yellow=isYellow;
    return 1;
}

// Orthographic rasterization with a depth buffer. The original material is unlit.
static void triangle(U *out,const U *tex,const Vertex *v,U a,U b,U c){
    Point p=screen[a], q=screen[b], r=screen[c];
    float dx=q.x-p.x,dy=q.y-p.y,ex=r.x-p.x,ey=r.y-p.y;
    float det=dx*ey-dy*ex;
    if(det>-.0001f && det<.0001f) return;
    int x0=bounded((int)low(p.x,low(q.x,r.x)),N-1), x1=bounded((int)high(p.x,high(q.x,r.x)),N-1);
    int y0=bounded((int)low(p.y,low(q.y,r.y)),N-1), y1=bounded((int)high(p.y,high(q.y,r.y)),N-1);
    for(int y=y0;y<=y1;y++)for(int x=x0;x<=x1;x++){
        float X=x+.5f-p.x,Y=y+.5f-p.y;
        float j=(X*ey-Y*ex)/det,k=(dx*Y-dy*X)/det,i=1-j-k;
        if(i<0||j<0||k<0) continue;
        int at=y*N+x;
        float z=i*p.z+j*q.z+k*r.z;
        if(z<=depth[at]) continue;
        depth[at]=z;
        int u=bounded((int)(1024*(v[a].u*i+v[b].u*j+v[c].u*k)),1023);
        int t=bounded((int)(1024*(v[a].v*i+v[b].v*j+v[c].v*k)),1023);
        U pixel=tex[t*1024+u]|0xff000000;
        // Eyelids follow the face in bind space, even as the head turns.
        if(eyes && v[a].z>1.16f && v[a].y<-.13f){
            float X=(i*v[a].x+j*v[b].x+k*v[c].x)*610+224;
            float Y=444-610*(i*v[a].z+j*v[b].z+k*v[c].z-1.02f);
            int left=X<224;
            float h=Y-(left?276:265)-(yellow?10:0);
            float w=X-(left?163:301)+(yellow?7:0);
            if(w>-45 && w<44 && h>-38 && h<39){
                float lid=(eyes==1?-9:11)-w*w*.007f;
                if(eyes==2 || h<lid+4) pixel=yellow?0xfffad1a6:0xfff8c89f;
                if(w>-34 && w<34 && h>lid-4 && h<lid+4) pixel=0xff181315;
            }
        }
        out[at]=pixel;
    }
}

API void drawRig(U *out,int clip,float dt,float turn,int blink){
    eyes=blink;
    if(!rig || clip<0 || clip>=END_DANCES) return;
    const Vertex *v=(const Vertex*)(rig+11);
    const U *idx=(const U*)(v+rig[0]);
    const float *frames=(const float*)(idx+rig[1]);
    int offset=0,total=0;
    for(int i=0;i<CLIPS;i++){
        if(clip<CLIPS && i<clip) offset+=rig[i+2];
        total+=rig[i+2];
    }
    const U *tex=(const U*)(frames+STRIDE*total);
    if(clip!=last){
        for(int i=0;i<STRIDE;i++) startPose[i]=pose[i];
        elapsed=last<0?.18f:0; last=clip;
    }
    elapsed+=dt;
    int procedural=clip>=CLIPS;
    float hop=0;
    if(procedural){
        hop=dancePose(clip,elapsed);
        turn*=.25f;
    }
    int count=procedural?1:rig[clip+2];
    float frame=clip==IDLE && blink>=3 ? 85 : elapsed*(clip==IDLE?12:24);
    if(blink>=3) eyes=blink==3 ? 2 : 0;  // 4 keeps painted glasses and fixed expressions intact.
    int f=(int)frame%count;
    const float *m=frames+(offset+f)*STRIDE,*next=frames+(offset+(f+1)%count)*STRIDE;
    float blend=low(1,elapsed/.18f);
    for(int i=0;i<STRIDE;i++){
        int k=track[i/12]*12+i%12;
        float target=procedural?bent[i]:m[k]+(next[k]-m[k])*(frame-(int)frame);
        pose[i]=startPose[i]+blend*(target-startPose[i]);
    }
    const float *bones=ragdoll(dt,clip);
    yaw+=(turn+spin*.025f-yaw)*low(1,dt*7);
    // Half-angle tangent gives a rotation without a math runtime.
    float cs=(1-yaw*yaw)/(1+yaw*yaw),sn=2*yaw/(1+yaw*yaw);
    float bottom=100,top=-100;
    for(U i=0;i<rig[0];i++){
        float x=0,y=0,z=0;
        for(int j=0;j<4;j++){
            float w=v[i].w[j]; if(!w) continue;
            const float *b=bones+12*joint[v[i].joint[j]];
            float X=v[i].x,Y=v[i].y,Z=v[i].z;
            x+=w*(b[0]*X+b[1]*Y+b[2]*Z+b[3]);
            y+=w*(b[4]*X+b[5]*Y+b[6]*Z+b[7]);
            z+=w*(b[8]*X+b[9]*Y+b[10]*Z+b[11]);
        }
        screen[i]=(Point){cs*x-sn*y,z,-sn*x-cs*y};
        bottom=low(bottom,z); top=high(top,z);
    }
    float scale=(N-10)/high(1.76f,top-bottom);
    if(roll!=0){
        // Rotate around the body centre, then fit the whole silhouette inside
        // the same alpha-tested window, even with arms and legs fully extended.
        float a=roll*.5f,b=a*a;
        float s=a*(1-b*(.16666667f-b*(.00833333f-b*.00019841f)));
        float c=1-b*(.5f-b*(.04166667f-b*(.00138889f-b*.00002480f)));
        float cr=c*c-s*s,sr=2*s*c,mid=(top+bottom)*.5f;
        // Blend back to foot anchoring as the landing pose settles upright.
        float mix=low(1,roll*roll*12);
        mid=bottom+(mid-bottom)*mix+(N*.5f-4)/scale*(1-mix);
        float radius=0;
        for(U i=0;i<rig[0];i++){
            float x=screen[i].x,y=screen[i].y-mid;
            screen[i].x=x*cr+y*sr;
            screen[i].y=y*cr-x*sr;
            radius=high(radius,high(high(screen[i].x,-screen[i].x),high(screen[i].y,-screen[i].y)));
        }
        if(mix==1) scale=low(scale,(N*.5f-5)/high(.01f,radius));
        bottom=-(N*.5f-4)/scale;
    }
    // The normal projection anchors the lowest foot. Leave room for both
    // feet to clear the floor without cropping tall hats on a jump.
    if(hop>0) bottom-=low(hop,high(0,(N-10)/scale-(top-bottom)));
    for(U i=0;i<rig[0];i++){
        screen[i].x=N*.5f+screen[i].x*scale;
        screen[i].y=N-4-(screen[i].y-bottom)*scale;
    }
#ifdef RETARDIO_GL
    if(renderGL(out,v,idx,tex)) return;
#endif
    for(int i=0;i<N*N;i++){out[i]=0;depth[i]=-100;}
    for(U i=0;i<rig[1];i+=3) triangle(out,tex,v,idx[i],idx[i+1],idx[i+2]);
}
