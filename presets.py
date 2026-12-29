"""Shared settings object and the number-key presets."""
import numpy as np

import particles as P
from physics import rng


class Settings:
    def __init__(self):
        self.dt = 0.01
        self.substeps = 3
        self.time_x = 1.0
        self.C = 12.0            # speed of light, length units / time unit
        self.coulomb = 0.0
        self.gravity = 0.0
        self.B = [0.0, 0.0, 0.0]
        self.E = [0.0, 0.0, 0.0]
        self.pair_thr = 5.0      # MeV
        self.pair_prob = 0.03
        self.inel_prob = 0.9
        self.bmode = 0           # 0 reflect, 1 wrap, 2 absorb
        self.size = 18.0         # box half-size
        self.psize = 0.2
        self.trail = 40
        self.show_photons = True
        self.auto_orbit = 0.06
        self.spawn_type = P.PROTON
        self.spawn_ke = 1.0
        self.spread = 0.05

    def defaults_for_preset(self):
        d = Settings()
        for k in ("dt", "substeps", "time_x", "C", "coulomb", "gravity", "B", "E",
                  "pair_thr", "pair_prob", "inel_prob", "bmode", "size", "psize", "trail"):
            setattr(self, k, getattr(d, k))


def _rand_dirs(n, planar=False):
    v = rng.normal(size=(n, 3))
    if planar:
        v[:, 2] *= 0.08
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def _fire(sim, t, pos, d, ke, n=1, spread=0.0):
    sim.spawn(t, pos, d, ke, n=n, spread=spread)


def beam(sim, S):
    """Proton beam into a block of nucleons: hadronic cascade."""
    S.B = [0, 0, 1.0]
    L = S.size
    n = 60
    pos = rng.normal(size=(n, 3)) * np.array([1.2, 1.2, 1.2])
    t = rng.choice([P.PROTON, P.NEUTRON], n)
    sim.add(t, pos, rng.normal(size=(n, 3)) * 0.02)
    for k in range(14):
        _fire(sim, P.PROTON, np.array([-0.95 * L + k * -0.0, rng.normal() * 0.4, rng.normal() * 0.4]) + np.array([-k * 1.6, 0, 0]),
              [1, 0, 0], 25.0)


def cyclotron(sim, S):
    S.B = [0, 0, 3.0]
    types = [P.ELECTRON, P.POSITRON, P.MUON, P.ANTIMUON, P.PROTON, P.PIPLUS, P.PIMINUS]
    for _ in range(70):
        t = int(rng.choice(types))
        d = _rand_dirs(1, planar=True)[0]
        sim.spawn(t, rng.normal(size=3) * 0.5, d, rng.uniform(0.3, 2.0))


def gas(sim, S):
    types = [P.PROTON, P.NEUTRON, P.ELECTRON, P.POSITRON, P.MUON, P.ANTIMUON, P.PIPLUS, P.PIMINUS]
    L = S.size
    for _ in range(260):
        t = int(rng.choice(types))
        sim.spawn(t, rng.uniform(-L, L, 3) * 0.8, _rand_dirs(1)[0], rng.uniform(0.05, 1.5))


def collider(sim, S):
    S.B = [0, 0, 2.0]
    L = S.size
    for k in range(10):
        y, z = rng.normal(size=2) * 0.15
        sim.spawn(P.PROTON, np.array([-0.95 * L + k * -2.0, y, z]), [1, 0, 0], 100.0)
        sim.spawn(P.PROTON, np.array([0.95 * L + k * 2.0, -y, -z]), [-1, 0, 0], 100.0)


def epem(sim, S):
    S.B = [0, 0, 0.6]
    L = S.size
    for k in range(40):
        y, z = rng.normal(size=2) * 0.3
        sim.spawn(P.ELECTRON, np.array([-0.9 * L + k * -0.9 % 10, y, z]), [1, 0, 0], 3.0)
        sim.spawn(P.POSITRON, np.array([0.9 * L - k * -0.9 % 10, -y, -z]), [-1, 0, 0], 3.0)


def photon_storm(sim, S):
    S.pair_prob = 0.06
    S.B = [0, 0, 0.8]
    L = S.size
    n = 50
    sim.add([P.PROTON] * n, rng.uniform(-L, L, (n, 3)) * 0.6, np.zeros((n, 3)))
    for _ in range(45):
        d = _rand_dirs(1)[0]
        sim.spawn(P.PHOTON, -d * L * 0.9 * rng.uniform(0.5, 1), d, 10 ** rng.uniform(-2, 0.7))


def antimatter(sim, S):
    S.B = [0, 0, 0.5]
    L = S.size
    for k in range(25):
        y, z = rng.normal(size=2) * 0.8
        sim.spawn(P.PROTON, np.array([-0.9 * L, y, z]) + [-k * 0.0, 0, 0], [1, 0, 0], 1.5, spread=0.03)
        sim.spawn(P.ANTIPROTON, np.array([0.9 * L, -y, -z]), [-1, 0, 0], 1.5, spread=0.03)


def nbody(sim, S):
    S.gravity = 0.4
    n = 130
    pos = rng.normal(size=(n, 3)) * 5.0
    pos[:, 2] *= 0.35
    t = rng.choice([P.PROTON, P.NEUTRON], n)
    r = np.linalg.norm(pos[:, :2], axis=1) + 0.5
    vcirc = 0.65 * np.sqrt(S.gravity * n * 0.94 * r / (8.0**2))
    tang = np.stack([-pos[:, 1], pos[:, 0], np.zeros(n)], axis=1)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-9
    beta = vcirc / S.C
    q = tang * (P.MASS[t] * beta / np.sqrt(1 - beta**2))[:, None]
    sim.add(t, pos, q)


PRESETS = {
    "1 Beam": beam,
    "2 Cycl": cyclotron,
    "3 Gas": gas,
    "4 LHC": collider,
    "5 e+e-": epem,
    "6 Gamma": photon_storm,
    "7 p-pbar": antimatter,
    "8 N-body": nbody,
    "9 Play": lambda sim, S: None,
    "0 Min": lambda sim, S: None,
}


def apply_preset(name, sim, S):
    sim.clear()
    S.defaults_for_preset()
    PRESETS[name](sim, S)
