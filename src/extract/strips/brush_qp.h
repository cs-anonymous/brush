#pragma once
#include "stroke_strip_src/Utils.h"
#include <Eigen/Sparse>

// CSC matrices, read synchronously by Clarabel. Rows are equalities first,
// followed by upper bounds. Keep the optimizer outside the upstream sources.
using Solver = int (*)(int, int, int, int*, int*, double*, double*, int*, int*, double*, double*, double*);
inline thread_local Solver solve_qp = nullptr;

struct BrushQP {
  using Matrix = Eigen::SparseMatrix<double>;
  using Triplet = Eigen::Triplet<double>;
  std::vector<Triplet> eq, le, h;
  std::vector<double> rhs, bounds, reference;

  void pin(int i, double value) {
    eq.emplace_back(rhs.size(), i, 1.);
    rhs.push_back(value);
  }
  void step(int i, int j, double min_delta) {
    le.emplace_back(bounds.size(), i, 1.);
    le.emplace_back(bounds.size(), j, -1.);
    bounds.push_back(-min_delta);
  }
  bool solve(const std::vector<LinExpr>& speed, const std::vector<LinExpr>& align,
             bool initial, double lambda, std::vector<double>& x) {
    const int n = x.size() + (initial ? align.size() : 0);
    std::vector<double> q(n), sol(n);
    auto square = [&](const LinExpr& term) {
      for (auto [i, a] : term.var_idx_coeff) {
        q[i] += 2 * term.const_coeff * a;
        for (auto [j, b] : term.var_idx_coeff)
          if (i <= j) h.emplace_back(i, j, 2 * a * b);
      }
    };
    for (auto& t : speed) square(t);
    int aux = x.size();
    for (auto& t : align) {
      if (!initial) {
        square(t);
        continue;
      }
      // Original l1_norm(add_length=false) omits the constant on the first pass.
      q[aux] = align.size() > 6 * speed.size() ? 1e-4 : 1e-3;
      for (double sign : {-1., 1.}) {
        for (auto [i, c] : t.var_idx_coeff)
          le.emplace_back(bounds.size(), i, sign * c);
        le.emplace_back(bounds.size(), aux, -1.);
        bounds.push_back(0);
      }
      ++aux;
    }
    for (int i = 0; i < int(reference.size()); ++i) {
      h.emplace_back(i, i, 2 * lambda);
      q[i] -= 2 * lambda * reference[i];
    }
    const int fixed = rhs.size();
    for (auto& t : le) eq.emplace_back(fixed + t.row(), t.col(), t.value());
    rhs.insert(rhs.end(), bounds.begin(), bounds.end());
    Matrix P(n,n), A(rhs.size(),n);
    P.setFromTriplets(h.begin(), h.end());
    A.setFromTriplets(eq.begin(), eq.end());
    if (!solve_qp || !solve_qp(n, A.rows(), fixed, P.outerIndexPtr(), P.innerIndexPtr(),
          P.valuePtr(), q.data(), A.outerIndexPtr(), A.innerIndexPtr(), A.valuePtr(),
          rhs.data(), sol.data())) return false;
    std::copy_n(sol.begin(), x.size(), x.begin());
    return true;
  }
};
