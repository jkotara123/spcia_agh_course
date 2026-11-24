// SPDX-FileCopyrightText: 2015 - 2021 Marcin Łoś <marcin.los.91@gmail.com>
// SPDX-License-Identifier: MIT

#include <cstdlib>
#include "pollution.hpp"

int main(int argc, char* argv[]) {
    ads::dim_config dim{2, 40};
    ads::timesteps_config steps{iterations, 1e-5};
    int ders = 1;

    ads::config_2d c{dim, dim, steps, ders};
    ads::problems::heat_2d sim{c};

    // Opcjonalne argumenty z terminala: ./program [siła] [czas_startu] [odstęp] [czas_strzału] [liczba_strzałów]
    if (argc > 1) sim.cannon_amp      = std::atof(argv[1]);
    if (argc > 2) sim.cannon_t0       = std::atof(argv[2]);
    if (argc > 3) sim.cannon_period   = std::atof(argv[3]);
    if (argc > 4) sim.cannon_duration = std::atof(argv[4]);
    if (argc > 5) sim.cannon_shots    = std::atoi(argv[5]);

    sim.run();
}