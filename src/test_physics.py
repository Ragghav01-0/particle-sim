"""Checks of the physics. Run:  .venv/bin/python src/test_physics.py"""
import numpy as np

import particles as P
from physics import Sim, decay_products
from presets import Settings, apply_preset

rng = np.random.default_rng(1)


def totals(sim):
    E, q = sim.total_four_momentum()
    return np.array([E, *q]), P.CHARGE[sim.t].sum(), P.BARYON[sim.t].sum()


def test_decays_conserve():
    for parent, kids in P.DECAYS.items():
        assert P.CHARGE[parent] == P.CHARGE[kids].sum() and P.BARYON[parent] == P.BARYON[kids].sum()
        for _ in range(200):
            q = rng.normal(size=3) * 10 ** rng.uniform(-2, 2)
            E = np.sqrt(q @ q + P.MASS[parent] ** 2)
            out = decay_products(E, q, P.MASS[kids])
            assert abs(sum(e for e, _ in out) - E) < 1e-7 * E
            assert np.allclose(sum(p for _, p in out), q, rtol=0, atol=1e-7 * E)
            for (e, p), m in zip(out, P.MASS[kids]):  # each product has the right mass
                assert abs(np.sqrt(p @ p + m * m) - e) < 1e-7 * E


def test_collisions_conserve():
    types = np.flatnonzero(P.COLLIDES)
    seen = dict(collisions=0, annihilations=0, inelastic=0)
    for k in range(3000):
        sim = Sim(Settings())
        pair = [(P.ELECTRON, P.POSITRON), (P.PROTON, P.ANTIPROTON), (P.PROTON, P.NEUTRON), rng.choice(types, 2)][k % 4]
        q = rng.normal(size=(2, 3)) * 10 ** rng.uniform(-1, 1.5)
        q[0, 0], q[1, 0] = abs(q[0, 0]), -abs(q[1, 0])  # towards each other
        sim.add(pair, [[-0.01, 0, 0], [0.01, 0, 0]], q)
        p0, charge, baryon = totals(sim)
        sim.interactions(0.0)
        p1, charge1, baryon1 = totals(sim)
        assert np.allclose(p0, p1, rtol=0, atol=1e-9 * p0[0])
        assert (charge, baryon) == (charge1, baryon1)
        for key in seen:
            seen[key] += sim.stats[key]
    assert sum(seen.values()) == 3000 and min(seen.values()) > 100, seen


def test_beams_fly_in_from_outside():
    S = Settings()
    sim = Sim(S)
    apply_preset(0, sim, S)
    sim.substep(S.dt)
    assert (sim.q[:, 0] > 20).sum() == 14


def test_walls_keep_particles_in():
    S = Settings()
    sim = Sim(S)
    apply_preset(2, sim, S)
    for _ in range(200):
        sim.step()
    assert np.abs(sim.x).max() <= S.size + 1  # a collision can push one slightly past the wall


def test_speed_never_lengthens_the_timestep():
    for speed in (0.0, 0.5, 1.0, 1.7, 3.0):
        S = Settings()
        S.time_x = speed
        sim = Sim(S)
        used = []
        sim.substep = used.append
        sim.step()
        assert max(used) <= S.dt and np.isclose(sum(used), S.dt * S.substeps * speed)


if __name__ == "__main__":
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            test()
            print("ok ", name)
