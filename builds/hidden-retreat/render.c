// Voxel ray tracer over Minecraft block models (preview only).
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <pthread.h>
#include <string.h>
typedef struct { float lo[3],hi[3]; float m[9]; float t[3]; float uv[6][4]; int tex[6]; int rot[6]; int tint[6]; int shade; } El;
typedef struct { const uint16_t*g; int nx,ny,nz; const El*el; const int*start; const int*full; const uint8_t*tx; int W,H; float o[3],f[3],r[3],u[3]; float fov; int ortho; float osz; int shadow; const uint8_t*lite; uint8_t*out; int t0,t1; } Job;
static const float SUN[3]={0.46f,0.80f,0.39f};
static int hitel(const Job*J,const El*e,const float*o,const float*d,float*tb,float*col,int*face){
  float lo[3],ld[3];
  for(int i=0;i<3;i++){ lo[i]=e->m[i*3]*o[0]+e->m[i*3+1]*o[1]+e->m[i*3+2]*o[2]+e->t[i]; ld[i]=e->m[i*3]*d[0]+e->m[i*3+1]*d[1]+e->m[i*3+2]*d[2]; }
  float t0=-1e9,t1=1e9;int f0=-1,f1=-1;
  for(int i=0;i<3;i++){
    if(fabsf(ld[i])<1e-7f){ if(lo[i]<e->lo[i]||lo[i]>e->hi[i])return 0; continue; }
    float a=(e->lo[i]-lo[i])/ld[i],b=(e->hi[i]-lo[i])/ld[i];int fa=i*2,fb=i*2+1;
    if(a>b){float q=a;a=b;b=q;int k=fa;fa=fb;fb=k;}
    if(a>t0){t0=a;f0=fa;} if(b<t1){t1=b;f1=fb;}
  }
  if(t0>t1+1e-6f)return 0;
  for(int k=0;k<2;k++){
    float t=k?t1:t0;int f=k?f1:f0; if(f<0||t<1e-4f||t>=*tb)continue;
    if(e->tex[f]<0)continue;
    float p[3];for(int i=0;i<3;i++)p[i]=lo[i]+ld[i]*t;
    float s,v; // 0..1 across the face, v down
    float w[3];for(int i=0;i<3;i++){float L=e->hi[i]-e->lo[i];w[i]=L>1e-6f?(p[i]-e->lo[i])/L:0;}
    switch(f){case 0:s=w[2];v=1-w[1];break;case 1:s=1-w[2];v=1-w[1];break;case 2:s=w[0];v=1-w[2];break;case 3:s=w[0];v=w[2];break;case 4:s=1-w[0];v=1-w[1];break;default:s=w[0];v=1-w[1];}
    for(int q=0;q<e->rot[f];q++){float a=s;s=v;v=1-a;}
    float U=e->uv[f][0]+(e->uv[f][2]-e->uv[f][0])*s,V=e->uv[f][1]+(e->uv[f][3]-e->uv[f][1])*v;
    int iu=(int)floorf(U*0.9999f),iv=(int)floorf(V*0.9999f);iu&=15;iv&=15;
    const uint8_t*c=J->tx+(e->tex[f]*256+iv*16+iu)*4;
    if(c[3]<20)continue;
    *tb=t;*face=f;for(int i=0;i<3;i++)col[i]=c[i]/255.f;col[3]=c[3]/255.f;
    if(e->tint[f]){int T=e->tint[f];col[0]*=((T>>16)&255)/255.f;col[1]*=((T>>8)&255)/255.f;col[2]*=(T&255)/255.f;}
    // world normal
    float n[3]={0,0,0};n[f/2]=(f&1)?1:-1;
    col[4]=e->m[0]*n[0]+e->m[3]*n[1]+e->m[6]*n[2];col[5]=e->m[1]*n[0]+e->m[4]*n[1]+e->m[7]*n[2];col[6]=e->m[2]*n[0]+e->m[5]*n[1]+e->m[8]*n[2];
    col[7]=e->shade;
    return 1;
  }
  return 0;
}
static int trace(const Job*J,const float*o,const float*d,float tmin,float maxd,int shadowray,float*ht,float*col,int*cell){
  int n[3]={J->nx,J->ny,J->nz};float t=tmin;
  float ta=tmin,tb=maxd;
  for(int i=0;i<3;i++){ if(fabsf(d[i])<1e-8f){if(o[i]<0||o[i]>=n[i])return 0;continue;} float a=(0-o[i])/d[i],b=(n[i]-o[i])/d[i];if(a>b){float q=a;a=b;b=q;} if(a>ta)ta=a;if(b<tb)tb=b; }
  if(ta>=tb)return 0; t=ta+1e-4f;
  int c[3],st[3];float tm[3],td[3];
  for(int i=0;i<3;i++){float p=o[i]+d[i]*t;c[i]=(int)floorf(p);if(c[i]<0)c[i]=0;if(c[i]>=n[i])c[i]=n[i]-1;st[i]=d[i]>0?1:-1;td[i]=fabsf(d[i])<1e-8f?1e30f:fabsf(1/d[i]);tm[i]=fabsf(d[i])<1e-8f?1e30f:((c[i]+(d[i]>0))-o[i])/d[i];}
  while(t<tb){
    int b=J->g[((size_t)c[0]*n[1]+c[1])*n[2]+c[2]];
    if(b&&J->start[b+1]>J->start[b]&&!(shadowray&&J->full[b]==2)){
      float lo[3]={o[0]-c[0],o[1]-c[1],o[2]-c[2]};float best=1e9;float cc[8];int fc;int hit=0;float tc[8];
      float te=fminf(tm[0],fminf(tm[1],tm[2]));
      for(int k=J->start[b];k<J->start[b+1];k++){float tt=best;if(hitel(J,&J->el[k],lo,d,&tt,cc,&fc)&&tt>=tmin&&tt<best&&tt<te+0.6f){best=tt;memcpy(tc,cc,sizeof cc);hit=1;}}
      if(hit){*ht=best;memcpy(col,tc,sizeof tc);cell[0]=c[0];cell[1]=c[1];cell[2]=c[2];cell[3]=b;return 1;}
    }
    int a=tm[0]<tm[1]?(tm[0]<tm[2]?0:2):(tm[1]<tm[2]?1:2);
    t=tm[a];tm[a]+=td[a];c[a]+=st[a];if(c[a]<0||c[a]>=n[a])return 0;
  }
  return 0;
}
static void*run(void*v){Job*J=v;
  for(int y=J->t0;y<J->H;y+=J->t1)for(int x=0;x<J->W;x++){
    float px=(2*(x+.5f)/J->W-1),py=(1-2*(y+.5f)/J->H)*J->H/J->W;float o[3],d[3];
    if(J->ortho){for(int i=0;i<3;i++){o[i]=J->o[i]+J->r[i]*px*J->osz+J->u[i]*py*J->osz;d[i]=J->f[i];}}
    else{float L=0;for(int i=0;i<3;i++){o[i]=J->o[i];d[i]=J->f[i]+(J->r[i]*px+J->u[i]*py)*J->fov;L+=d[i]*d[i];}L=sqrtf(L);for(int i=0;i<3;i++)d[i]/=L;}
    float acc[3]={0,0,0},A=1,tmin=0;
    for(int layer=0;layer<6&&A>.03f;layer++){
      float ht,col[8];int c[4];
      if(!trace(J,o,d,tmin,900,0,&ht,col,c)){float k=.5f+.5f*d[1];acc[0]+=A*(.72f-.25f*k);acc[1]+=A*(.84f-.17f*k);acc[2]+=A*(.97f);A=0;break;}
      float N[3]={col[4],col[5],col[6]};float dn=N[0]*d[0]+N[1]*d[1]+N[2]*d[2];if(dn>0)for(int i=0;i<3;i++)N[i]=-N[i];
      float nl=N[0]*SUN[0]+N[1]*SUN[1]+N[2]*SUN[2];float s=0;
      if(J->shadow){ if(nl>0||col[7]==0){float p[3];for(int i=0;i<3;i++)p[i]=o[i]+d[i]*ht+N[i]*.004f;float h2,c2[8];int cc[4];if(!trace(J,p,SUN,.002f,260,1,&h2,c2,cc))s=col[7]==0?.55f:nl;} }
      float amb=J->shadow?(.50f+.12f*N[1]+.05f*fabsf(N[0])):(.80f+.14f*N[1]+.10f*fabsf(N[0]));
      float L=amb+.62f*s;
      if(J->lite){ // block light glow
        int q[3];for(int i=0;i<3;i++){q[i]=(int)floorf(o[i]+d[i]*ht+N[i]*.05f);}
        if(q[0]>=0&&q[1]>=0&&q[2]>=0&&q[0]<J->nx&&q[1]<J->ny&&q[2]<J->nz){float l=J->lite[((size_t)q[0]*J->ny+q[1])*J->nz+q[2]]/15.f;L=fmaxf(L*(J->shadow?1:.35f+.0f),0)+l*l*.75f;}
      }
      if(J->full[c[3]]==3)L=1.25f;
      float al=col[3]>=.98f?1:col[3];
      float fog=J->ortho?0:1-expf(-ht/900);
      for(int i=0;i<3;i++){float v=col[i]*L;if(v>1)v=1;float F=i==0?.72f:i==1?.84f:.97f;v=v*(1-fog)+F*fog;acc[i]+=A*al*v;}
      A*=1-al;tmin=ht+(al<1?.02f:0)+1e-3f;
    }
    for(int i=0;i<3;i++){float v=acc[i];J->out[(y*J->W+x)*3+i]=(uint8_t)(255*fminf(1,fmaxf(0,v)));}
  }return 0;}
void render(const uint16_t*g,int nx,int ny,int nz,const El*el,const int*start,const int*full,const uint8_t*tx,int W,int H,const float*cam,float fov,int ortho,float osz,int shadow,const uint8_t*lite,uint8_t*out){
  Job J[8];pthread_t th[8];
  for(int i=0;i<8;i++){Job*j=&J[i];j->g=g;j->nx=nx;j->ny=ny;j->nz=nz;j->el=el;j->start=start;j->full=full;j->tx=tx;j->W=W;j->H=H;memcpy(j->o,cam,12);memcpy(j->f,cam+3,12);memcpy(j->r,cam+6,12);memcpy(j->u,cam+9,12);j->fov=fov;j->ortho=ortho;j->osz=osz;j->shadow=shadow;j->lite=lite;j->out=out;j->t0=i;j->t1=8;pthread_create(&th[i],0,run,j);}
  for(int i=0;i<8;i++)pthread_join(th[i],0);
}
int elsize(void){return sizeof(El);}
// flood block light: emit[] per state, opaque[] per state
void light(const uint16_t*g,int nx,int ny,int nz,const uint8_t*emit,const uint8_t*op,uint8_t*L){
  size_t N=(size_t)nx*ny*nz;size_t cap=1<<22,h=0,t=0;uint32_t*q=malloc(cap*4);
  for(size_t i=0;i<N;i++){L[i]=emit[g[i]];if(L[i]>1){q[t++]=(uint32_t)i;if(t==cap){cap*=2;q=realloc(q,cap*4);}}}
  while(h<t){size_t i=q[h++];int l=L[i];if(l<2)continue;int z=i%nz,y=(i/nz)%ny,x=i/nz/ny;
    const long d[6]={1,-1,nz,-nz,(long)nz*ny,-(long)nz*ny};const int ok[6]={z<nz-1,z>0,y<ny-1,y>0,x<nx-1,x>0};
    for(int k=0;k<6;k++)if(ok[k]){size_t j=i+d[k];if(op[g[j]]||L[j]>=l-1)continue;L[j]=l-1;if(t==cap){cap*=2;q=realloc(q,cap*4);}q[t++]=(uint32_t)j;}}
  free(q);
}
