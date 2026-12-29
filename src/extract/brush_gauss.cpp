// CPU fitting kernel for B6A geometry. One black Stroke composites once.
// Parameters use 1024 image coordinates, with centers at half-integers.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
namespace {
constexpr int N = 1024;
struct Point {
  double x, y;
  Point operator+(Point p) const { return {x + p.x, y + p.y}; }
  Point operator-(Point p) const { return {x - p.x, y - p.y}; }
  Point operator*(double a) const { return {x * a, y * a}; }
  void operator+=(Point p) {
    x += p.x;
    y += p.y;
  }
  double dot(Point p) const { return x * p.x + y * p.y; }
  double length() const { return sqrt(dot(*this)); }
};
struct Param {
  Point p;
  double radius, alpha, core;
};
struct Sample {
  Point p;
  double s, r, a;
  int left, k;
  double t, u;
};
struct Hit {
  int id, i;
  float t, x, y, r, a, d, value;
};
struct Trace {
  vector<Sample> line;
  vector<double> h;
  vector<Hit> hits;
};
// Natural spline second derivatives solve a symmetric tridiagonal system.
// The same solver transports gradients from second derivatives back to RHS.
void solve(const vector<double> &h, vector<Point> &b) {
  int n = b.size();
  vector<double> c(n);
  for (int i = 1; i < n - 1; i++) {
    double z = 1 / (2 * (h[i - 1] + h[i]) - h[i - 1] * c[i - 1]);
    c[i] = h[i] * z;
    b[i] = (b[i] - b[i - 1] * h[i - 1]) * z;
  }
  for (int i = n - 2; i > 0; i--)
    b[i] += b[i + 1] * (-c[i]);
}
double edge(double h, double j, double v, double w) {
  double m = ((2 * h + j) * v - h * w) / (h + j);
  return m * v <= 0 ? 0 : copysign(min(abs(m), 3 * abs(v)), v);
}
void sample(Trace &tr, const Param *p, int n, const double *pos, int m) {
  auto &h = tr.h;
  auto &s = tr.line;
  vector<Point> b(n);
  for (int i = 0; i < n - 1; i++)
    h.push_back(max(1e-6, (p[i + 1].p - p[i].p).length()));
  for (int i = 1; i < n - 1; i++)
    b[i] = (p[i + 1].p - p[i].p) * (6 / h[i]) -
           (p[i].p - p[i - 1].p) * (6 / h[i - 1]);
  solve(h, b);
  s.push_back({p[0].p, 0, 0, 0, 0, 0, 0, 0});
  for (int i = 0; i < n - 1; i++) {
    int steps = max(3, int(ceil(h[i] * (960. / 1024) / .7)));
    for (int j = 1; j <= steps; j++) {
      double t = double(j) / steps, u = 1 - t;
      Point q = p[i].p * u + p[i + 1].p * t +
                (b[i] * (u * u * u - u) + b[i + 1] * (t * t * t - t)) *
                    (h[i] * h[i] / 6);
      s.push_back(
          {q, s.back().s + (q - s.back().p).length(), 0, 0, i, 0, t, 0});
    }
  }
  // PCHIP diameter, linear alpha on the same normalized arc-length knots.
  vector<double> slope(m), v(m), l(m);
  for (int i = 0; i < m - 1; i++) {
    l[i] = pos[i + 1] - pos[i];
    v[i] = (p[i + 1].radius - p[i].radius) / l[i];
  }
  if (m == 2)
    slope[0] = slope[1] = v[0];
  if (m > 2) {
    slope[0] = edge(l[0], l[1], v[0], v[1]);
    slope[m - 1] = edge(l[m - 2], l[m - 3], v[m - 2], v[m - 3]);
    for (int i = 1; i < m - 1; i++)
      if (v[i] * v[i - 1] > 0)
        slope[i] =
            3 * (l[i] + l[i - 1]) /
            ((2 * l[i] + l[i - 1]) / v[i - 1] + (l[i] + 2 * l[i - 1]) / v[i]);
  }
  int k = 0;
  for (auto &q : s) {
    double z = q.s / max(1e-8, s.back().s);
    while (k + 2 < m && z > pos[k + 1])
      ++k;
    q.k = k;
    if (m == 1) {
      q.r = p[0].radius;
      q.a = p[0].alpha;
      continue;
    }
    double t = q.u = (z - pos[k]) / l[k], u = 1 - t;
    q.r = (1 + 2 * t) * u * u * p[k].radius +
          (1 + 2 * u) * t * t * p[k + 1].radius +
          l[k] * t * u * (u * slope[k] - t * slope[k + 1]);
    q.a = p[k].alpha * u + p[k + 1].alpha * t;
  }
}
void raster(Trace &tr, double core, vector<int> &index, double *blank,
            const unsigned char *hidden = nullptr) {
  auto &s = tr.line;
  auto &hits = tr.hits;
  float f = 2.8 / (1 - core);
  // A masked knot interval is part of the centerline but deposits no ink.
  // Clip neighboring round caps at the cut, including earlier samples.
  int first = 0, last = -1;
  auto visible = [&](int j) { return !hidden || !hidden[s[j + 1].left]; };
  for (int i = 0; i < max(1, int(s.size()) - 1); i++) {
    auto &a = s[i], &b = s[min(int(s.size()) - 1, i + 1)];
    if (hidden && s.size() > 1 && i >= last) {
      if (!visible(i))
        continue;
      first = i;
      last = i + 1;
      while (last + 1 < int(s.size()) && visible(last))
        ++last;
    }
    bool cap0 = first > 0 && a.s - s[first].s < 12;
    bool cap1 = last > 0 && last + 1 < int(s.size()) && s[last].s - b.s < 12;
    float x = a.p.x - .5, y = a.p.y - .5, dx = b.p.x - a.p.x,
          dy = b.p.y - a.p.y;
    float inv = 1 / max(1e-10f, dx * dx + dy * dy), rad = max(a.r, b.r);
    int x0 = max(0, int(ceil(x + min(dx, 0.f) - rad))),
        x1 = min(N - 1, int(x + max(dx, 0.f) + rad));
    int y0 = max(0, int(ceil(y + min(dy, 0.f) - rad))),
        y1 = min(N - 1, int(y + max(dy, 0.f) + rad));
    for (int v = y0; v <= y1; v++)
      for (int u = x0; u <= x1; u++) {
        float t = clamp(((u - x) * dx + (v - y) * dy) * inv, 0.f, 1.f);
        float rx = u - x - t * dx, ry = v - y - t * dy, d2 = rx * rx + ry * ry;
        float r = a.r + (b.r - a.r) * t;
        if (d2 >= r * r)
          continue;
        Point center{u + .5, v + .5};
        if (cap0 && (center - s[first].p).dot(s[first + 1].p - s[first].p) < 0)
          continue;
        if (cap1 && (center - s[last].p).dot(s[last].p - s[last - 1].p) > 0)
          continue;
        float d = sqrt(d2), z = max(0.f, (d / r - float(core)) * f);
        float opacity = a.a + (b.a - a.a) * t;
        float val = opacity * expf(-.5f * z * z);
        int id = v * N + u, &j = index[id];
        if (j < 0) {
          j = hits.size();
          hits.push_back({});
        }
        if (val > hits[j].value)
          hits[j] = {id, i, t, rx, ry, r, opacity, d, val};
      }
  }
  for (auto &hit : hits) {
    index[hit.id] = -1;
    blank[hit.id] *= 1. - hit.value;
  }
}
// Approximate gradient. Freeze chord lengths, projection and arc fractions,
// and use linear interpolation to distribute the PCHIP radius gradient.
double backward(const Trace &tr, Param *grad, int n, int m, double core,
                const double *ref, const double *blank, double eps,
                double bias = 0) {
  auto &s = tr.line;
  vector<Param> g(s.size());
  double gain = 0;
  for (auto &hit : tr.hits) {
    int j = hit.id;
    double rest = blank[j] / (1. - hit.value);
    double err = ref[j] - blank[j];
    gain += abs(ref[j] - rest) - abs(err);
    double w = rest * (err / sqrt(err * err + eps * eps) - bias);
    double z = hit.d / hit.r;
    double a = w * hit.value / hit.a, b = 0;
    Point dp{};
    if (z > core) {
      double coef =
          w * hit.value * (z - core) * 7.84 / ((1 - core) * (1 - core));
      dp = Point{hit.x, hit.y} * (coef / (hit.r * hit.d));
      b = coef * z / hit.r;
      grad->core += coef * (1 - z) / (1 - core);
    }
    auto add = [&](int i, double t) {
      g[i].p += dp * t;
      g[i].radius += b * t;
      g[i].alpha += a * t;
    };
    add(hit.i, 1 - hit.t);
    if (hit.t > 0)
      add(hit.i + 1, hit.t);
  }
  vector<Point> adj(n);
  auto &h = tr.h;
  for (int j = 0; j < int(s.size()); j++) {
    auto &q = s[j];
    int i = q.left;
    auto apply = [&](int k, double t) {
      grad[k].p += g[j].p * t;
      if (n > 1 && k > 0 && k < n - 1)
        adj[k] += g[j].p * ((t * t * t - t) * h[i] * h[i] / 6);
    };
    apply(i, 1 - q.t);
    if (n > 1)
      apply(i + 1, q.t);
    auto paint = [&](int k, double t) {
      grad[k].radius += g[j].radius * t;
      grad[k].alpha += g[j].alpha * t;
    };
    paint(q.k, 1 - q.u);
    if (m > 1)
      paint(q.k + 1, q.u);
  }
  solve(h, adj);
  for (int i = 1; i < n - 1; i++) {
    grad[i - 1].p += adj[i] * (6 / h[i - 1]);
    grad[i].p += adj[i] * (-6 / h[i - 1] - 6 / h[i]);
    grad[i + 1].p += adj[i] * (6 / h[i]);
  }
  return gain;
}
} // namespace
extern "C" void render_masked(int count, const int *layout, const Param *p,
                              const double *pos, const double *ref,
                              double *blank, Param *grad, double *gain,
                              double eps, double bias,
                              const unsigned char *hidden) {
  vector<Trace> traces(count);
  vector<int> index(N * N, -1);
  fill(blank, blank + N * N, 1.);
  for (int i = 0; i < count; i++) {
    int start = layout[i * 3], n = layout[i * 3 + 1], m = layout[i * 3 + 2];
    sample(traces[i], p + start, n, pos + start, m);
    raster(traces[i], p[start].core, index, blank,
           hidden ? hidden + start : nullptr);
  }
  for (int i = 0; i < count; i++) {
    int start = layout[i * 3];
    gain[i] = backward(traces[i], grad + start, layout[3 * i + 1],
                       layout[3 * i + 2], p[start].core, ref, blank, eps, bias);
  }
}

extern "C" void render(int count, const int *layout, const Param *p,
                       const double *pos, const double *ref, double *blank,
                       Param *grad, double *gain, double eps, double bias) {
  render_masked(count, layout, p, pos, ref, blank, grad, gain, eps, bias,
                nullptr);
}

// Discrete coordinate descent on the true quantization grid. Score the pixels
// touched by a candidate against the same image with this stroke omitted.
extern "C" void polish_masked(int count, int *layout, Param *p, double *pos,
                              const double *ref, double *blank,
                              double tolerance, int passes, int adapt,
                              unsigned char *hidden, double width_toll) {
  vector<int> index(N * N, -1);
  vector<double> scratch(N * N, 1.);
  for (int k = 0; k < count; k++) {
    int start = layout[k * 3], &n = layout[k * 3 + 1], m = layout[k * 3 + 2];
    auto q = p + start;
    auto cuts = hidden ? hidden + start : nullptr;
    auto pinned = [&](int i) {
      return cuts && (cuts[i] || (i && cuts[i - 1]));
    };
    auto draw = [&](double *canvas) {
      Trace tr;
      sample(tr, q, n, pos + start, m);
      raster(tr, q->core, index, canvas, cuts);
      return tr;
    };
    auto original = draw(scratch.data());
    for (auto &hit : original.hits) {
      blank[hit.id] /= 1. - hit.value;
      scratch[hit.id] = 1.;
    }
    auto cost = [&]() {
      double total = 0;
      auto trial = draw(scratch.data());
      for (auto &hit : trial.hits) {
        int j = hit.id;
        total += abs(ref[j] - blank[j] * scratch[j]) - abs(ref[j] - blank[j]);
        // At Dice 0.91, minimizing L1 - 0.09 * total ink targets the
        // same decision boundary as maximizing the overlap ratio.
        if (adapt)
          total -= .09 * blank[j] * hit.value;
        scratch[j] = 1.;
      }
      if (cuts) {
        // Discourage rapid reversals of the fitted spline at a 6 px scale.
        const auto &s = trial.line;
        double worst = 0;
        for (int j = 0, l = 0, r = 0; j < int(s.size()); ++j) {
          while (l < j && s[j].s - s[l].s > 6.4)
            ++l;
          while (r + 1 < int(s.size()) && s[r].s - s[j].s < 5.9)
            ++r;
          if (s[j].s - s[l].s < 5.5 || s[r].s - s[j].s < 5.5)
            continue;
          Point u = s[j].p - s[l].p, v = s[r].p - s[j].p;
          worst =
              max(worst, .55 - u.dot(v) / max(1e-8, u.length() * v.length()));
        }
        total += 140 * worst * worst;
      }
      return total;
    };
    double best = cost();
    auto simplify = [&]() {
      for (int i = n - 2; i > 0; i--) {
        if (pinned(i))
          continue;
        Point keep = q[i].p;
        if (max(abs(q[i - 1].p.x - q[i + 1].p.x),
                abs(q[i - 1].p.y - q[i + 1].p.y)) > 260 * 4. / 15 + 1e-6 ||
            (q[i - 1].p - q[i + 1].p).length() < .1)
          continue;
        for (int j = i; j < n - 1; j++)
          q[j].p = q[j + 1].p;
        if (cuts)
          for (int j = i; j < n - 1; ++j)
            cuts[j] = cuts[j + 1];
        n--;
        double c = cost();
        // Deleting a knot also changes both neighboring spans. Test small
        // displacements before charging that error to the simpler model.
        if (cuts && c > best + tolerance && c < best + 3 * tolerance + 12) {
          Point before[] = {q[i - 1].p, q[i].p};
          for (int j : {i - 1, i}) {
            if (pinned(j))
              continue;
            Point center = q[j].p, choice = center;
            auto valid = [](Point d) {
              return d.length() >= 1.5 &&
                     max(abs(d.x), abs(d.y)) < 260 * 4. / 15 + 1e-6;
            };
            for (Point delta :
                 {Point{1, 0}, Point{-1, 0}, Point{0, 1}, Point{0, -1},
                  Point{1, 1}, Point{1, -1}, Point{-1, -1}, Point{-1, 1}}) {
              Point v = center + delta * (4. / 15);
              if ((j && !valid(v - q[j - 1].p)) ||
                  (j + 1 < n && !valid(v - q[j + 1].p)))
                continue;
              q[j].p = v;
              double trial = cost();
              if (trial < c) {
                choice = v;
                c = trial;
              }
            }
            q[j].p = choice;
          }
          if (c > best + tolerance) {
            q[i - 1].p = before[0];
            q[i].p = before[1];
          }
        }
        if (c <= best + tolerance)
          best = c;
        else {
          n++;
          for (int j = n - 1; j > i; j--)
            q[j].p = q[j - 1].p;
          if (cuts) {
            for (int j = n - 1; j > i; --j)
              cuts[j] = cuts[j - 1];
            cuts[i] = 0;
          }
          q[i].p = keep;
        }
      }
    };
    if (tolerance >= 0)
      simplify();
    // A pressure knot also carries opacity. Remove both or neither.
    if (width_toll >= 0) {
      auto t = pos + start;
      auto copy_style = [&](int to, int from) {
        q[to].radius = q[from].radius;
        q[to].alpha = q[from].alpha;
        t[to] = t[from];
      };
      for (int i = m - 2; i > 0; --i) {
        Param old = q[i];
        double u = t[i];
        for (int j = i; j < m - 1; ++j)
          copy_style(j, j + 1);
        --m;
        double c = cost();
        if (c <= best + width_toll)
          best = c;
        else {
          ++m;
          for (int j = m - 1; j > i; --j)
            copy_style(j, j - 1);
          q[i] = old;
          t[i] = u;
        }
      }
      layout[k * 3 + 2] = m;
    }
    for (int pass = 0; pass < passes; pass++) {
      bool changed = false;
      for (int i = 0; i < n; i++) {
        if (pinned(i))
          continue;
        Point orig = q[i].p, choice = orig;
        for (auto d :
             {Point{1, 0}, Point{-1, 0}, Point{0, 1}, Point{0, -1}, Point{1, 1},
              Point{-1, -1}, Point{1, -1}, Point{-1, 1}}) {
          Point v = orig + d * (4. / 15);
          auto valid = [&](Point a) {
            Point b = a - v;
            return b.length() > .1 &&
                   max(abs(b.x), abs(b.y)) < 260 * 4. / 15 + 1e-6;
          };
          if ((i > 0 && !valid(q[i - 1].p)) ||
              (i + 1 < n && !valid(q[i + 1].p)))
            continue;
          q[i].p = v;
          double c = cost();
          if (c < best - 1e-5) {
            best = c;
            choice = v;
            changed = true;
          }
        }
        q[i].p = choice;
      }
      auto tune = [&](double &v, double step, double low, double high) {
        double orig = v, choice = v;
        for (double d : {-step, step}) {
          v = orig + d;
          if (v < low - 1e-6 || v > high + 1e-6)
            continue;
          double c = cost();
          if (c < best - 1e-5) {
            best = c;
            choice = v;
            changed = true;
          }
        }
        v = choice;
      };
      if (adapt) {
        auto t = pos + start;
        for (int i = 1; i + 1 < m; i++) {
          if (pass == 0)
            tune(t[i], .06, t[i - 1] + .02, t[i + 1] - .02);
          tune(t[i], .02, t[i - 1] + .02, t[i + 1] - .02);
        }
      }
      for (int i = 0; i < m; i++) {
        if (adapt) {
          tune(q[i].radius, (pass ? 3. : 8.) / 30, .4, 5.);
          tune(q[i].alpha, (pass ? 8. : 24.) / 255, 1. / 255, 254. / 255);
        }
        tune(q[i].radius, 1. / 30, 1. / 30, 5.);
        tune(q[i].alpha, (pass ? 2. : 6.) / 255, 1. / 255, 254. / 255);
      }
      tune(q->core, (pass ? 1. : 3.) / 255, 0, .75);
      if (!changed)
        break;
    }
    draw(blank);
  }
}

extern "C" void polish(int count, int *layout, Param *p, double *pos,
                       const double *ref, double *blank, double tolerance,
                       int passes, int adapt) {
  polish_masked(count, layout, p, pos, ref, blank, tolerance, passes, adapt,
                nullptr, -1);
}

// Compare two independent strokes to one continuous replacement. For each
// proposal keep the rest of the drawing fixed. Only touch covered pixels.
extern "C" void evaluate_group(int count, const int *layout, const Param *p,
                               const double *pos, const double *ref,
                               double *blank, int trials, const int *pairs,
                               const int *candidate, Param *params,
                               const double *knots, double *loss, int steps,
                               const int *third) {
  vector<int> index(N * N, -1);
  vector<Trace> original(count);
  fill(blank, blank + N * N, 1.);
  for (int i = 0; i < count; i++) {
    auto l = layout + 3 * i;
    sample(original[i], p + l[0], l[1], pos + l[0], l[2]);
    raster(original[i], p[l[0]].core, index, blank);
  }
  auto error = [&](int j, double value) {
    return abs(value - ref[j]) + .09 * value;
  };
  auto remove = [&](const Trace &tr) {
    double delta = 0;
    for (auto &h : tr.hits) {
      auto &v = blank[h.id];
      double old = v;
      v /= 1. - h.value;
      delta += error(h.id, v) - error(h.id, old);
    }
    return delta;
  };
  for (int i = 0; i < trials; i++) {
    auto &left = original[pairs[2 * i]], &right = original[pairs[2 * i + 1]];
    double base = remove(left);
    if (&left != &right)
      base += remove(right);
    auto extra = third && third[i] >= 0 ? &original[third[i]] : nullptr;
    if (extra)
      base += remove(*extra);
    auto l = candidate + 3 * i;
    int n = l[1], m = l[2], len = max(n, m);
    auto q = params + l[0];
    vector<Param> init(q, q + len), best = init, grad(len);
    vector<double> momentum(5 * len), variance(5 * len);
    loss[i] = 1e30;
    for (int step = 0; step <= steps; step++) {
      Trace tr;
      sample(tr, q, n, knots + l[0], m);
      raster(tr, q->core, index, blank);
      double decay = 1. - .95 * step / max(1, steps);
      if (step < steps) {
        fill(grad.begin(), grad.end(), Param{});
        backward(tr, grad.data(), n, m, q->core, ref, blank,
                 .015 + .055 * decay, .09);
      }
      double cost = base - remove(tr);
      if (cost < loss[i]) {
        loss[i] = cost;
        copy(q, q + len, best.begin());
      }
      if (step == steps)
        break;
      for (int j = 0; j < len; j++) {
        auto move = [&](int d, double &value, double g, double rate, double low,
                        double high) {
          int k = 5 * j + d;
          double &a = momentum[k], &b = variance[k];
          a = .87 * a + .13 * g;
          b = .97 * b + .03 * g * g;
          value = clamp(value - rate * decay * a / (sqrt(b) + 1e-6), low, high);
        };
        if (j < n) {
          Point v = init[j].p;
          move(0, q[j].p.x, grad[j].p.x, .14, v.x - 3, v.x + 3);
          move(1, q[j].p.y, grad[j].p.y, .14, v.y - 3, v.y + 3);
        }
        if (j < m) {
          move(2, q[j].radius, grad[j].radius, .18, .45, 5.);
          move(3, q[j].alpha, grad[j].alpha, .055, .01, 254. / 255);
        }
        if (!j)
          move(4, q->core, grad[0].core, .035, 0., .74);
      }
    }
    copy(best.begin(), best.end(), q);
    auto restore = [&](const Trace &stroke) {
      for (auto &h : stroke.hits)
        blank[h.id] *= 1. - h.value;
    };
    restore(left);
    if (&left != &right)
      restore(right);
    if (extra)
      restore(*extra);
  }
}

extern "C" void evaluate(int count, const int *layout, const Param *p,
                         const double *pos, const double *ref, double *blank,
                         int trials, const int *pairs, const int *candidate,
                         Param *params, const double *knots, double *loss,
                         int steps) {
  evaluate_group(count, layout, p, pos, ref, blank, trials, pairs, candidate,
                 params, knots, loss, steps, nullptr);
}
