"""Adapt a private build copy of StripMaker's bundled MIT StrokeStrip for Brush."""

import os
from pathlib import Path
import shutil
import subprocess

here = Path(__file__).resolve().parent
root = here.parents[2]
work = root / "build/fusion/brush-gauss/strips"


def prepare(upstream):
    # Leave the upstream checkout and notices untouched.
    dest = work / "native"
    shutil.copytree(
        upstream,
        dest,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns(".git", "build", "_external"),
    )
    strip = dest / "stroke_strip_src"

    def edit(name, changes):
        path = strip / name
        s = path.read_text()
        for start, stop, replacement in changes:
            a = s.index(start)
            b = s.index(stop, a) if stop else len(s)
            s = s[:a] + replacement + s[b:]
        path.write_text(
            "// Modified for Brush: small-cluster orientation, Clarabel parameterization, no width solve.\n"
            + s
        )

    edit(
        "Context.h",
        [
            ("#include <gurobi", "#include <oneapi", ""),
            ("  void optimize_model", "  // bool debug", ""),
        ],
    )
    edit(
        "Context.cpp",
        [
            (
                "namespace {",
                None,
                "Context::Context(bool) : MAXTHREADS(tbb::global_control::max_allowed_parallelism, 1) {}\n",
            )
        ],
    )
    edit(
        "Utils.h",
        [
            ("#include <gurobi", "#include <mutex", ""),
            ("GRBLinExpr", "struct LinExpr", ""),
            (
                "  double getValue",
                "template <typename RetType>",
                """
  double getValue(const std::vector<double>& x) const {
    double v = const_coeff;
    for (auto [i,c] : var_idx_coeff) v += c*x.at(i);
    return v;
  }
};
""",
            ),
        ],
    )
    edit("Utils.cpp", [("double LinExpr::getValue", "void center_cluster", "")])
    edit(
        "FittingEigenSparse.cpp",
        [
            (
                "  GRBModel",
                "std::vector<glm::dvec2>\nFittingEigenSparse::fit_positions",
                '  throw std::logic_error("Brush supplies its own widths");\n}\n\n',
            )
        ],
    )
    edit(
        "StrokeOrientation.cpp",
        [
            (
                "  GRBModel",
                "StrokeOrientation::PairOrientation",
                """
  // Fix stroke zero, enumerate all remaining binary orientations.
  int n = cluster.strokes.size();
  if (n < 1 || n > 3) throw std::logic_error("Expected one to three strokes");
  double weights[3][3]{};
  for (int i=0; i<n; ++i) for (int j=i+1; j<n; ++j) {
    auto edge = orient_stroke_pair(cluster.strokes[i], cluster.strokes[j]);
    weights[i][j] = edge.weight * edge.orientation;
  }
  int best = 0;
  double cost = 0;
  for (int mask=2; mask<(1<<n); mask+=2) {
    double value = 0;
    for (int i=0; i<n; ++i) for (int j=i+1; j<n; ++j)
      if (((mask>>i) ^ (mask>>j)) & 1) value += weights[i][j];
    if (value < cost) { cost = value; best = mask; }
  }
  std::vector<int> dirs(n,1);
  for (int i=1; i<n; ++i) if (best & (1<<i)) dirs[i] = -1;
  return dirs;
}

""",
            )
        ],
    )
    edit(
        "Parameterization.cpp",
        [
            (
                "#include <chrono>",
                "#include <cmath>",
                '#include "brush_qp.h"\n#include <chrono>\n',
            ),
            ("  GRBModel", "  std::map<size_t,", "  BrushQP qp;\n"),
            (
                "  std::vector<GRBVar>",
                "  for (size_t j",
                "  std::vector<double> param_vars;\n",
            ),
            (
                "      param_vars.push_back(",
                "    }\n  }",
                "      param_vars.push_back(0);\n",
            ),
            (
                "      model.addConstr(param_vars",
                "                      0.5 *",
                """      qp.step(to_array_index(stroke_idx, i), to_array_index(stroke_idx, i+1),
""",
            ),
            (
                "      model.addConstr(\n",
                "  for (auto &stroke : cluster->strokes) {\n    for (size_t i = 0; i < stroke.u.size();",
                """
      qp.pin(to_array_index(pt.stroke_idx, std::ceil(pt.i)), dist_from_cut);
    }
  } else {
    qp.pin(to_array_index(s_min_u,0),lambda == 0 ? 0 : cluster->strokes[s_min_u].u.front());
  }
  if (lambda > 0)
    for (auto& s : cluster->strokes)
      for (double u : s.u) qp.reference.push_back(u);
  if (!qp.solve(velocity_terms, alignment_terms, initial, lambda, param_vars)) {
    cluster->param_failed = true;
    return obj_term_values;
  }
  double min_u = *std::min_element(param_vars.begin(), param_vars.end());
  for (size_t j=0; j<cluster->strokes.size(); ++j) {
    auto& s = cluster->strokes[j];
    for (size_t i=0; i<s.points.size(); ++i) s.u.at(i)=param_vars.at(to_array_index(j,i));
  }
""",
            ),
            ("  double obj = model.get", "  std::vector<double> velocity_values", ""),
        ],
    )
    util = dest / "src/Util.cpp"
    util.write_text(
        "// Modified for Brush: use POSIX mkdir on Linux.\n"
        + util.read_text().replace("#ifndef __APPLE__", "#ifdef _WIN32")
    )
    return dest


if __name__ == "__main__":
    src = prepare(
        Path(os.environ.get("STRIPMAKER", root / "build/prior/StripMaker-main"))
    )
    subprocess.run(
        [
            "make",
            "-f",
            str(here / "Makefile"),
            "-j",
            os.getenv("JOBS", "12"),
            "BRIDGE=" + str(here),
        ],
        cwd=src,
        check=True,
    )
