// One stroke per call. Max coverage avoids darker joins along the same path.
// The profile, normalized arc length and flat cuts match the BGa2 line viewer.
#include <algorithm>
#include <cmath>
struct Sample { double x, y, r, a, s; };

extern "C" int coverage(int size, const Sample* p, int last, double core,
                        int count, const int* runs, float* alpha, float* arc, int* ids) {
    int used = 0;
    for(int k=0; k<count; ++k) {
        int begin=runs[k*2], end=runs[k*2+1];
        Sample lo=p[begin], hi=p[end];
        for(int i=begin; i<std::max(begin+1,end); ++i) {
            Sample a=p[i], b=p[std::min(last,i+1)];
            double dx=b.x-a.x, dy=b.y-a.y, den=std::max(1e-14,dx*dx+dy*dy);
            double r=std::max(a.r,b.r);
            int x0=std::max(0,int(std::floor(std::min(a.x,b.x)-r)));
            int x1=std::min(size,int(std::ceil(std::max(a.x,b.x)+r)));
            int y0=std::max(0,int(std::floor(std::min(a.y,b.y)-r)));
            int y1=std::min(size,int(std::ceil(std::max(a.y,b.y)+r)));
            for(int y=y0; y<y1; ++y) for(int x=x0; x<x1; ++x) {
                double u=x+.5, v=y+.5;
                double t=std::clamp(((u-a.x)*dx+(v-a.y)*dy)/den,0.,1.);
                double d=std::hypot(u-a.x-t*dx,v-a.y-t*dy), radius=a.r+(b.r-a.r)*t;
                if(d>=radius) continue;
                if(begin>0 && (u-lo.x)*(p[begin+1].x-lo.x)+(v-lo.y)*(p[begin+1].y-lo.y)<0) continue;
                if(end<last && (u-hi.x)*(hi.x-p[end-1].x)+(v-hi.y)*(hi.y-p[end-1].y)<0) continue;
                double z=std::max(0.,d/radius-core)*2.8/(1-core);
                float opacity=(a.a+(b.a-a.a)*t)*std::exp(-.5*z*z);
                int j=y*size+x;
                if(opacity>alpha[j]){
                    if(alpha[j]==0) ids[used++]=j;
                    alpha[j]=opacity;
                    arc[j]=a.s+(b.s-a.s)*t;
                }
            }
        }
    }
    return used;
}
