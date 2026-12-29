#include "brush_qp.h"
#include "src/Logger.h"
#include "src/Util.h"
#include "src/solve/SolveLazy.h"
#include "src/solve/SolveUtil.h"

static Cluster single(int id, int n, const double *xy, double width) {
  Cluster c{};
  Cluster::Stroke s{};
  s.stroke_ind = s.cluster_ind = id;
  for (int i = 0; i < n; ++i)
    s.points.emplace_back(xy[2 * i] / width, xy[2 * i + 1] / width);
  s.u.resize(n);
  c.strokes.push_back(s);
  c.original_input_strokes.push_back(s);
  c.fit.centerline = s.points;
  c.fit.cluster_idx = id;
  return c;
}

// Examples from high-confidence disjoint pairs within the current image.
// Separate this map from the upstream globals so the local pass stays local.
static std::map<size_t, FeatureVector> examples;
extern "C" __attribute__((visibility("default"))) void reset_strips() {
  examples.clear();
  solve_context.cluster_features.clear();
  solve_context.merged_cluster_cache.clear();
}

extern "C" __attribute__((visibility("default"))) int
compare_strips(Solver solver, int stage, int count, const int *ids,
               const int *sizes, const double *xy, double width, int capacity,
               double *points, double *result) {
  try {
    solve_qp = solver;
    context.debug_viz = false;
    logger().set_level(spdlog::level::err);
    auto &ctx = solve_context;
    ctx.stage = SolveContext::SolveStage::Initial;
    ctx.cluster_features.clear();
    ctx.width = ctx.height = std::ceil(1024 / width);
    ctx.norm_thickness = 1;
    ctx.input_thickness = width;
    auto read = [&](int i) {
      auto c = single(ids[i], sizes[i], xy, width);
      xy += 2 * sizes[i];
      return c;
    };
    auto a = read(0), b = read(1);
    if (count == 3) {
      // Fit the first two, then include all original strokes in the next solve.
      Cluster seed{};
      compute_feature(a, b, seed, ctx.width, ctx.height, 1, "");
      if (seed.fit.centerline.empty() || seed.strokes.size() != 2)
        return 0;
      a = std::move(seed);
      for (auto &s : a.strokes)
        s.cluster_ind = ids[0];
      for (auto &s : a.original_input_strokes)
        s.cluster_ind = ids[0];
      a.fit.cluster_idx = ids[0];
      b = read(2);
    }
    if (stage == 2) {
      if (examples.empty())
        return -3;
      ctx.cluster_features = examples;
      ctx.stage = SolveContext::SolveStage::Split_Merging;
    }
    Cluster merged{};
    PredictionInfo info{};
    double score = -1;
    compare_cluster_single(a, b, merged, ctx.width, ctx.height, 1, info, score,
                           "");
    if (stage == 1 && score >= .5 && !merged.fit.centerline.empty()) {
      auto &f = examples.emplace(ids[0], FeatureVector(ctx.width, ctx.height))
                    .first->second;
      f.compute_typical(merged, 1, &ctx.matching_pair, false, "");
    }
    result[0] = score;
    result[1] = info.decision;
    result[2] = info.feature_vec.size();
    if (info.feature_vec.size() > 33)
      return -4;
    std::copy(info.feature_vec.begin(), info.feature_vec.end(), result + 3);
    auto &q = merged.fit.centerline;
    if (q.size() > size_t(capacity))
      return -2;
    for (size_t i = 0; i < q.size(); ++i) {
      points[2 * i] = q[i].x * width;
      points[2 * i + 1] = q[i].y * width;
    }
    return int(q.size());
  } catch (...) {
    return -1;
  }
}
