"""Particle table. Masses in GeV (c = 1 for energy/momentum math).

Lifetimes are in *simulation* time units and heavily stylised so that decays
are watchable (real muon / pion / neutron lifetimes are wildly different).
Time dilation (tau_lab = gamma * tau) is real.
"""
import numpy as np

INF = float("inf")

#     name                   mass GeV   charge  baryon  tau     rgb                  radius (x psize)  collides
_TABLE = [
    ("Electron",               0.000511,  -1,  0,  INF,   (0.30, 0.65, 1.00),  0.9, True),
    ("Positron",               0.000511,  +1,  0,  INF,   (1.00, 0.45, 0.20),  0.9, True),
    ("Muon",                   0.10566,   -1,  0,  3.0,   (0.85, 0.35, 1.00),  2.0, True),
    ("Antimuon",               0.10566,   +1,  0,  3.0,   (1.00, 0.35, 0.70),  2.0, True),
    ("Electron neutrino",      0.0,        0,  0,  INF,   (0.55, 0.85, 0.85),  0.6, False),
    ("Electron antineutrino",  0.0,        0,  0,  INF,   (0.55, 0.75, 0.75),  0.6, False),
    ("Muon neutrino",          0.0,        0,  0,  INF,   (0.70, 0.90, 0.60),  0.6, False),
    ("Muon antineutrino",      0.0,        0,  0,  INF,   (0.60, 0.80, 0.50),  0.6, False),
    ("Photon",                 0.0,        0,  0,  INF,   (1.00, 0.95, 0.55),  0.7, False),
    ("Pion +",                 0.13957,   +1,  0,  1.2,   (0.30, 1.00, 0.55),  1.6, True),
    ("Pion −",                 0.13957,   -1,  0,  1.2,   (0.15, 0.80, 0.40),  1.6, True),
    ("Proton",                 0.93827,   +1,  1,  INF,   (1.00, 0.30, 0.30),  4.0, True),
    ("Neutron",                0.93957,    0,  1,  20.0,  (0.70, 0.70, 0.78),  4.0, True),
    ("Pion 0",                 0.13498,    0,  0,  0.05,  (0.95, 0.85, 0.30),  1.6, True),
    ("Antiproton",             0.93827,   -1, -1,  INF,   (0.30, 0.50, 1.00),  4.0, True),
]

NAMES = [r[0] for r in _TABLE]
MASS = np.array([r[1] for r in _TABLE])
CHARGE = np.array([r[2] for r in _TABLE], float)
BARYON = np.array([r[3] for r in _TABLE])
TAU = np.array([r[4] for r in _TABLE])
COLOR = np.array([r[5] for r in _TABLE])
RADF = np.array([r[6] for r in _TABLE])
COLLIDES = np.array([r[7] for r in _TABLE])

(ELECTRON, POSITRON, MUON, ANTIMUON, NU_E, NU_E_BAR, NU_MU, NU_MU_BAR,
 PHOTON, PIPLUS, PIMINUS, PROTON, NEUTRON, PI0, ANTIPROTON) = range(len(_TABLE))

# visible as a solid sphere (the rest are drawn as glowing streaks)
SOLID = COLLIDES.copy()
NEUTRINOS = np.array([NU_E, NU_E_BAR, NU_MU, NU_MU_BAR])

DECAYS = {
    MUON:     [ELECTRON, NU_E_BAR, NU_MU],
    ANTIMUON: [POSITRON, NU_E, NU_MU_BAR],
    PIPLUS:   [ANTIMUON, NU_MU],
    PIMINUS:  [MUON, NU_MU_BAR],
    NEUTRON:  [PROTON, ELECTRON, NU_E_BAR],
    PI0:      [PHOTON, PHOTON],
}
