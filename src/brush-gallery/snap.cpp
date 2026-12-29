// Local alpha-expansion on the triangle dual. Binary moves can snap a whole
// zigzag to an existing curve, even when moving one triangle would cost more.
#include <algorithm>
#include <cmath>
#include <numeric>
#include <vector>
using namespace std;

namespace {
struct Arc {int v, reverse; double cap;};
struct Cut {
  vector<vector<Arc>> graph;
  vector<int> level, cursor, queue;
  explicit Cut(int n):graph(n),level(n),cursor(n),queue(n){}
  void link(int a,int b,double cap,double back=0){
    Arc x{b,int(graph[b].size()),cap},y{a,int(graph[a].size()),back};
    graph[a].push_back(x);
    graph[b].push_back(y);
  }
  bool bfs(int s,int t){
    fill(level.begin(),level.end(),-1);
    level[s]=0;queue[0]=s;
    int n=1;
    for(int i=0;i<n;i++){
      int u=queue[i];
      for(auto a:graph[u])if(a.cap>1e-8 && level[a.v]<0){
        level[a.v]=level[u]+1;queue[n++]=a.v;
      }
    }
    return level[t]>=0;
  }
  double flow(int u,int t,double budget){
    if(u==t)return budget;
    for(int& i=cursor[u];i<int(graph[u].size());++i){
      auto& a=graph[u][i];
      if(a.cap<=1e-8||level[a.v]!=level[u]+1)continue;
      double f=flow(a.v,t,min(a.cap,budget));
      if(f>1e-8){
        a.cap-=f;graph[a.v][a.reverse].cap+=f;return f;
      }
    }
    return 0;
  }
  void solve(int s,int t){
    while(bfs(s,t)){
      fill(cursor.begin(),cursor.end(),0);
      while(flow(s,t,1e30)>1e-8){}
    }
  }
};
}

extern "C" void snap(int count,int classes,const int* nbr,const double* edge,
                     const double* fidelity,int* labels){
  vector<int> original(labels,labels+count), index(count,-1), order(classes);
  iota(order.begin(),order.end(),0);
  for(int pass=0;pass<3;++pass){
    vector<vector<int>> border(classes);
    for(int i=0;i<count;i++)
      for(int j=0;j<3;++j){
        int k=nbr[3*i+j];
        if(k>=0 && labels[k]!=labels[i])border[labels[i]].push_back(k);
      }
    // Large regions get the first opportunity to remove tendrils.
    if(!pass)stable_sort(order.begin(),order.end(),[&](int a,int b){
      return border[a].size()>border[b].size();
    });
    else reverse(order.begin(),order.end());
    int changes=0;
    for(int c:order){
      vector<int> patch;
      auto append=[&](int i){
        if(i>=0 && index[i]<0 && labels[i]!=c){
          index[i]=int(patch.size());patch.push_back(i);
        }
      };
      for(int i:border[c])append(i);
      int start=0;
      for(int r=0;r<6;r++){
        int end=int(patch.size());
        for(int a=start;a<end;a++)
          for(int j=0;j<3;j++)append(nbr[3*patch[a]+j]);
        start=end;
      }
      int n=int(patch.size());
      if(!n)continue;
      int s=n,t=n+1;
      Cut cut(n+2);
      for(int a=0;a<n;a++){
        int i=patch[a];
        // Source side keeps the current label. Sink side switches to c.
        double stay=original[i]==labels[i]?0:fidelity[i];
        double change=(original[i]==c?0:fidelity[i])+1e-6;
        for(int j=0;j<3;++j){
          int k=nbr[3*i+j];
          if(k<0)continue;
          int b=index[k];
          double w=edge[3*i+j];
          if(b<0){
            if(labels[k]!=labels[i])stay+=w;
            if(labels[k]!=c)change+=w;
          }else{
            if(labels[i]!=labels[k]){stay+=w*.5; w*=.5;}
            if(a<b)cut.link(a,b,w,w);
          }
        }
        cut.link(s,a,change);cut.link(a,t,stay);
      }
      cut.solve(s,t);
      for(int a=0;a<n;a++){
        index[patch[a]]=-1;
        if(cut.level[a]<0){labels[patch[a]]=c;changes++;}
      }
    }
    if(!changes)break;
  }
}
