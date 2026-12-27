// Triangle dual-graph fitting. All coordinates are in reference canvas pixels.
#include <algorithm>
#include <array>
#include <cmath>
#include <tuple>
#include <vector>
using namespace std;

namespace {
struct Point {
  double x, y;
};
struct Moments {
  // [1,x,y] Gram matrix, and cross moments with RGB.
  double n = 0, x = 0, y = 0, xx = 0, xy = 0, yy = 0;
  double c[3]{}, xc[3]{}, yc[3]{};
  void add(double u, double v, const unsigned char *p, double w) {
    n += w;
    x += w * u;
    y += w * v;
    xx += w * u * u;
    xy += w * u * v;
    yy += w * v * v;
    for (int k = 0; k < 3; k++) {
      c[k] += w * p[k];
      xc[k] += w * u * p[k];
      yc[k] += w * v * p[k];
    }
  }
  Moments operator+(const Moments &b) const {
    Moments s{n + b.n, x + b.x, y + b.y, xx + b.xx, xy + b.xy, yy + b.yy};
    for (int k = 0; k < 3; k++) {
      s.c[k] = c[k] + b.c[k];
      s.xc[k] = xc[k] + b.xc[k];
      s.yc[k] = yc[k] + b.yc[k];
    }
    return s;
  }
  // Explained sum of squares. The target's squared norm cancels on merging.
  double fit(double penalty) const {
    double solid = 0;
    for (double v : c)
      solid += v * v / n;
    if (n < 24)
      return solid;
    // Ridge regularization limits steep ramps across hard colour boundaries.
    double a = sqrt(max(0., xx - x * x / n) + 9 * n), b = (xy - x * y / n) / a;
    double d = sqrt(max(0., yy - y * y / n - b * b) + 9 * n);
    double uu = 0, uv = 0, vv = 0;
    for (int k = 0; k < 3; k++) {
      double u = (xc[k] - x * c[k] / n) / a,
             v = (yc[k] - y * c[k] / n - b * u) / d;
      uu += u * u;
      uv += u * v;
      vv += v * v;
    }
    double gain = (uu + vv + sqrt((uu - vv) * (uu - vv) + 4 * uv * uv)) / 2;
    return solid + max(0., gain - max(0.32 * penalty, 24 * n));
  }
};
struct Link {
  int a, b;
  double length;
};
struct Forest {
  vector<int> p;
  vector<Moments> m;
  explicit Forest(int n) : p(n), m(n) {
    for (int i = 0; i < n; i++)
      p[i] = i;
  }
  int root(int x) {
    while (x != p[x]) {
      p[x] = p[p[x]];
      x = p[x];
    }
    return x;
  }
  int join(int a, int b) {
    if (m[a].n < m[b].n)
      swap(a, b);
    p[b] = a;
    m[a] = m[a] + m[b];
    return a;
  }
};
double cross(Point a, Point b, double x, double y) {
  return (b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x);
}
} // namespace

extern "C" int partition(int size, int count, const Point *nodes,
                         const int *tri, const int *nbr, const int *ink,
                         const unsigned char *image, const float *confidence,
                         double penalty, int *owner, int *output) {
  Forest f(count);
  vector<int> seed(count);
  vector<Link> graph;
  vector<tuple<double, int, int>> gaps;
  // Assign every pixel centre to exactly one CCW triangle.
  for (int i = 0; i < count; i++) {
    Point a = nodes[tri[3 * i]], b = nodes[tri[3 * i + 1]],
          c = nodes[tri[3 * i + 2]];
    for (int y = int(min({a.y, b.y, c.y})); y < max({a.y, b.y, c.y}); y++) {
      for (int x = int(min({a.x, b.x, c.x})); x < max({a.x, b.x, c.x}); x++) {
        double u = x + .5, v = y + .5;
        if (cross(a, b, u, v) < -1e-8 || cross(b, c, u, v) < -1e-8 ||
            cross(c, a, u, v) < -1e-8)
          continue;
        int index = y * size + x;
        if (owner[index] >= 0)
          continue;
        owner[index] = i;
        double q = confidence[index];
        f.m[i].add(u, v, image + 3 * index, .55 + .45 * q);
        if (q > .8)
          seed[i] = 1;
      }
    }
    if (!f.m[i].n) {
      double x = (a.x + b.x + c.x) / 3, y = (a.y + b.y + c.y) / 3;
      int idx = min(size - 1, int(y)) * size + min(size - 1, int(x));
      f.m[i].add(x, y, image + 3 * idx, min(.2, cross(a, b, c.x, c.y) * .25));
    }
  }
  for (int i = 0; i < count; i++)
    for (int j = 0; j < 3; j++) {
      int k = nbr[3 * i + j];
      if (k <= i)
        continue;
      Point a = nodes[tri[3 * i + (j + 1) % 3]],
            b = nodes[tri[3 * i + (j + 2) % 3]];
      double w = hypot(a.x - b.x, a.y - b.y);
      bool stroke = ink[3 * i + j] > 0;
      graph.push_back({i, k, w * (stroke ? .12 : 1.)});
      if (stroke || (seed[i] && seed[k]))
        continue;
      double diff = 0;
      for (int ch = 0; ch < 3; ch++) {
        double d = f.m[i].c[ch] / f.m[i].n - f.m[k].c[ch] / f.m[k].n;
        diff += d * d;
      }
      if (diff < 3 * 15 * 15)
        gaps.emplace_back(-min(w, 6.) / (1 + diff / 120), i, k);
    }
  // Maximum spanning forest: propagate interior seeds through wide,
  // low-contrast channels. Defer disputed or high-contrast links.
  const auto atomic = f.m;
  sort(gaps.begin(), gaps.end());
  for (auto [score, i, k] : gaps) {
    int a = f.root(i), b = f.root(k);
    if (a == b || (seed[a] && seed[b]))
      continue;
    int s = seed[a] || seed[b];
    seed[f.join(a, b)] = s;
  }
  int first = 0;
  for (int i = 0; i < count; i++)
    first += f.root(i) == i;
  vector<double> quality(count);
  for (int i = 0; i < count; i++)
    if (f.p[i] == i)
      quality[i] = f.m[i].fit(penalty);
  // Batch by cost, progressively allowing longer and more costly merges.
  // Recompute both models before accepting any stale proposal.
  for (double limit : {.002, .015, .08, .32, 1., 1., 1.}) {
    for (auto &e : graph) {
      e.a = f.root(e.a);
      e.b = f.root(e.b);
      if (e.a > e.b)
        swap(e.a, e.b);
    }
    sort(graph.begin(), graph.end(),
         [](Link a, Link b) { return tie(a.a, a.b) < tie(b.a, b.b); });
    int n = 0;
    for (auto e : graph)
      if (e.a != e.b) {
        if (n && graph[n - 1].a == e.a && graph[n - 1].b == e.b)
          graph[n - 1].length += e.length;
        else
          graph[n++] = e;
      }
    graph.resize(n);
    vector<pair<double, int>> proposals;
    for (int i = 0; i < n; i++) {
      auto [a, b, w] = graph[i];
      double increase =
          quality[a] + quality[b] - (f.m[a] + f.m[b]).fit(penalty);
      double cost = increase / (penalty * (1 + .023 * w));
      if (cost < limit)
        proposals.emplace_back(cost, i);
    }
    sort(proposals.begin(), proposals.end());
    for (auto [cost, i] : proposals) {
      auto [u, v, w] = graph[i];
      int a = f.root(u), b = f.root(v);
      if (a == b)
        continue;
      double q = (f.m[a] + f.m[b]).fit(penalty);
      if (quality[a] + quality[b] - q < limit * penalty * (1 + .023 * w))
        quality[f.join(a, b)] = q;
    }
  }
  for (int i = 0; i < count; i++)
    output[i] = f.root(i);
  // Peel protruding triangles. A leaf can be removed safely. If two
  // neighbours share its label, require an alternate one-ring connection.
  for (int pass = 0; pass < 6; pass++) {
    int changes = 0;
    for (int step = 0; step < count; step++) {
      int i = pass % 2 ? count - step - 1 : step, a = output[i];
      int dest[3], same = 0, other = 0;
      for (int j = 0; j < 3; j++) {
        int k = nbr[3 * i + j];
        dest[j] = k >= 0 ? output[k] : -1;
        if (dest[j] == a)
          same++;
        else
          other = j;
      }
      if (same == 3 || !same)
        continue;
      if (same == 2) {
        if (dest[other] < 0)
          continue;
        int apex = tri[3 * i + other], cur = nbr[3 * i + (other + 1) % 3];
        while (cur >= 0 && cur != i && output[cur] == a) {
          int pos = 0;
          while (tri[3 * cur + pos] != apex)
            pos++;
          cur = nbr[3 * cur + (pos + 1) % 3];
        }
        if (cur != i)
          continue;
      }
      double cost[3]{};
      for (int j = 0; j < 3; j++) {
        Point u = nodes[tri[3 * i + (j + 1) % 3]],
              v = nodes[tri[3 * i + (j + 2) % 3]];
        cost[j] = hypot(u.x - v.x, u.y - v.y) * (ink[3 * i + j] ? .08 : 1.);
      }
      Moments minus = atomic[i];
      minus.n *= -1;
      minus.x *= -1;
      minus.y *= -1;
      minus.xx *= -1;
      minus.xy *= -1;
      minus.yy *= -1;
      for (int k = 0; k < 3; k++) {
        minus.c[k] *= -1;
        minus.xc[k] *= -1;
        minus.yc[k] *= -1;
      }
      Moments left = f.m[a] + minus;
      if (left.n < .01)
        continue;
      double q = left.fit(penalty), best = .01;
      int choice = -1;
      for (int b : dest)
        if (b >= 0 && b != a) {
          double shorter = 0;
          for (int k = 0; k < 3; k++)
            shorter += cost[k] * ((dest[k] == b) - (dest[k] == a));
          double gain = q - quality[a] + (f.m[b] + atomic[i]).fit(penalty) -
                        quality[b] + shorter * 1050;
          if (gain > best) {
            choice = b;
            best = gain;
          }
        }
      if (choice >= 0) {
        output[i] = choice;
        f.m[a] = left;
        quality[a] = q;
        f.m[choice] = f.m[choice] + atomic[i];
        quality[choice] = f.m[choice].fit(penalty);
        changes++;
      }
    }
    if (!changes)
      break;
  }
  return first;
}
