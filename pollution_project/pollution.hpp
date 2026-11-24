// SPDX-FileCopyrightText: 2015 - 2021 Marcin Łoś <marcin.los.91@gmail.com>
// SPDX-License-Identifier: MIT

#ifndef HEAT_HEAT_2D_HPP
#define HEAT_HEAT_2D_HPP

#include <galois/Timer.h>
#include <cmath>
#include <iostream>

#include "ads/output_manager.hpp"
#include "ads/simulation.hpp"

const int iterations = 30000;
namespace ads::problems {

class heat_2d : public simulation_2d {
private:
    using Base = simulation_2d;
    vector_type u, u_prev;

    output_manager<2> output;

public:
    double cannon_amp = 0.0;       // siła działka
    double cannon_t0 = 0.18;        // start w 60% czasu (krok 18000)
    double cannon_period = 0.02;    // przy 1 strzale musi być >= cannon_duration
    double cannon_duration = 0.02;  // czas trwania strzału (2000 kroków, do t = 0.20)
    int cannon_shots = 1;           // dokładnie jeden strzał

    explicit heat_2d(const config_2d& config)
    : Base{config}
    , u{shape()}
    , u_prev{shape()}
    , output{x.B, y.B, 200} { }

    double init_state(double x, double y) {
        return 0;
    }

private:
    void prepare_matrices() {
        y.fix_left();
        y.fix_right();
        Base::prepare_matrices();
    }

    void before() override {
        prepare_matrices();

        auto init = [this](double x, double y) { return init_state(x, y); };
        projection(u, init);
        solve(u);

        output.to_file(u, "init.data");
    }

    double s;
    void before_step(int iter, double /*t*/) override {
        using std::swap;
        swap(u, u_prev);
        const double d = 0.7;
        const double c = 10000;
        if (iter < c) {
            s = std::max(((cos(iter * 3.14159265358979 / c) - d) * 1 / (1 - d)), 0.);
        } else {
            s = 0.0;
        }
        std::cout << "\r" << iter << "/" << iterations << " (s=" << s << ")                          \r";
    }
    void step(int /*iter*/, double t) override {
        compute_rhs(t);
        solve(u);
    }

    void after_step(int iter, double /*t*/) override {
        if (iter % 100 == 0) {
            output.to_file(u, "out_%d.data", iter);
        }
    }

    double f(double y) {
        if (y <= 0.125) return (150 - 1200 * y) * s;
        return 0;
    }

    double dTy(double y) {
        if (y >= 0.6) return 0;
        return -3.2;
    }

    // Działko na środku (x = 0.5)
    double cannon(double x, double y, double t) const {
        if (cannon_amp == 0.0 || t < cannon_t0)
            return 0.0;
        if (t - cannon_t0 >= cannon_shots * cannon_period)
            return 0.0;

        double phase = std::fmod(t - cannon_t0, cannon_period);
        if (phase >= cannon_duration)
            return 0.0;

        const double pi = 3.14159265358979;
        const double width = 0.08;

        double pulse = std::sin(pi * phase / cannon_duration);
        double profile_x = std::exp(-std::pow((x - 0.5) / width, 2));
        double decay_y = std::exp(-y);

        return -cannon_amp * profile_x * decay_y * pulse;
    }

    const double k_x = 0.2, k_y = 0.05;
    void compute_rhs(double t) {
        auto& rhs = u;

        zero(rhs);
        for (auto e : elements()) {
            double J = jacobian(e);
            for (auto q : quad_points()) {
                double w = weight(q);
                auto p = point(e, q);
                double x = p[0];
                double y = p[1];
                for (auto a : dofs_on_element(e)) {
                    value_type v = eval_basis(e, q, a);
                    value_type u = eval_fun(u_prev, e, q);

                    double gradient_prod = k_x * u.dx * v.dx + k_y * u.dy * v.dy;
                    double val = u.val * v.val
                        - steps.dt * gradient_prod
                        + steps.dt * (dTy(y) + cannon(x, y, t)) * u.dy * v.val
                        + steps.dt * f(y) * v.val;
                    rhs(a[0], a[1]) += val * w * J;
                }
            }
        }
    }
};

}  // namespace ads::problems

#endif  // HEAT_HEAT_2D_HPP