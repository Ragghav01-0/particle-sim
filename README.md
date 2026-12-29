# Particle Sandbox: a real-time 3D particle-physics simulator

Particle Sandbox simulates relativistic particles in a box. They curve in electric and magnetic fields, collide, decay, annihilate and create new particles, while you change the physics with sliders and watch the result in 3D.

**Dont have much commits because I made this on a whim a long time ago and forgot to make a repo for this**

**Author:** Ragghav Karunagaran

![Two proton beams colliding, with curved tracks of the particles they produced](src/shots/collider.png)

*The Proton collider preset shortly after two proton beams meet. Red spheres are protons, green are charged pions, yellow are neutral pions and the glowing points are photons. Tracks curve because of a magnetic field along z.*

It is a toy model. The motion, time dilation and energy-momentum bookkeeping follow special relativity, but the lifetimes, particle sizes and reaction probabilities are chosen so that things are easy to watch. See [What is real and what is not](#what-is-real-and-what-is-not).

## Main results

| Check | Result |
|---|---|
| Energy and momentum in 12,000 random decays | conserved to 2 parts in 10⁹ or better |
| Energy and momentum in 12,000 random collisions and annihilations | conserved to 1 part in 10¹² or better |
| Orbit radius in a magnetic field, against the exact formula | within 0.3% |
| Energy of a particle circling in a magnetic field for 9,000 substeps | constant to 1 part in 10¹⁴ |
| Average lifetime of moving muons, against time dilation | within 1.5% up to γ = 20 (expected random scatter: 2%) |
| Total energy over 600 frames, presets 1 to 7 | constant to 3 parts in 10⁵ |

The details are under [Validation](#validation).

## Running it

You need Python 3.11 or newer and a graphics driver with OpenGL 3.3. I have only tested it with Python 3.12 on macOS (Apple M4).

```bash
git clone https://github.com/Ragghav01-0/particle-sim.git
cd particle-sim
./run.sh
```

The first time, `run.sh` calls `install.sh`, which sets up `.venv` and installs the packages while a small particle collision plays in the terminal. After that it starts the simulator straight away. You can also run `./install.sh` yourself, and its log is in `.venv/install.log`.

The scripts do not run in the Windows Command Prompt or PowerShell. There, use:

```
py -m venv .venv
.venv\Scripts\pip install -r src\requirements.txt
.venv\Scripts\python src\app.py
```

Options go after `./run.sh`:

| Option | Meaning | Default |
|---|---|---|
| `--preset NUMBER` | [Preset](#presets) to start with, from 1 to 9 | 4 |
| `--shot FILE FRAMES` | Run without showing a window, save a PNG after that many frames, then quit | off |

For example, this saves a picture of the cyclotron preset after 120 frames:

```bash
./run.sh --preset 2 --shot cyclotron.png 120
```

### Controls

| Input | Action |
|---|---|
| Drag / scroll | Orbit the camera / zoom |
| Click a particle | Show its energy, speed, charge, remaining lifetime and more. Click empty space to close |
| `N` | Select the next particle (hidden photons are skipped) |
| `1` to `9` | Load a preset |
| `Space` | Pause or resume |
| `H` | Hide or show the interface |
| `Y` | Show or hide photons |
| `C` | Remove all particles |
| `Esc` | Close an open drop-down, otherwise quit |

### Presets

| Key | Name | What happens |
|---|---|---|
| 1 | Proton beam | 14 protons at 25 GeV hit a block of 60 protons and neutrons and start a shower |
| 2 | Cyclotron | 70 mixed charged particles spiral in a strong magnetic field |
| 3 | Particle gas | 260 mixed particles bounce around the box |
| 4 | Proton collider | Two beams of 10 protons, 100 GeV each, collide head-on |
| 5 | Electron–positron | Beams of 40 electrons and 40 positrons at 3 GeV annihilate into photons or muon pairs |
| 6 | Gamma rays | 45 photons (10 MeV to 5 GeV) pass through 50 protons and create electron-positron pairs |
| 7 | Antimatter | 25 protons meet 25 antiprotons and annihilate into pions |
| 8 | N-body | 130 protons and neutrons collapse under a greatly exaggerated gravity |
| 9 | Empty box | Nothing, until you add particles from the Controls panel |

Energies are kinetic energies per particle.

![Photons creating electron-positron pairs near protons](src/shots/gamma.png)

*The Gamma rays preset. Yellow tracks are photons. Where one converts near a proton (red), an electron (blue) and a positron (orange) curl away in opposite directions.*

### Settings

![The Cyclotron preset with the Controls panel open and one electron selected](src/shots/controls.png)

*The Controls panel on the right, and the details of a selected electron on the left.*

Click **Controls** to open the panel. Drag a slider, or Cmd-click it (Ctrl-click on Windows and Linux) to type a value.

| Section | What it holds |
|---|---|
| Fields | All three components of the magnetic and electric fields |
| Forces | Strength of the Coulomb force and gravity between particles |
| Interactions | Pair-creation threshold and chance, and the chance that a high-energy collision is inelastic |
| Time | Speed, timestep, substeps per frame and the speed of light |
| Box and view | Walls that reflect, wrap around or absorb, box size, particle size, trail length, camera rotation, photons on or off |
| Add particles | Particle type, kinetic energy (1 MeV to 1,000 GeV) and spread, added singly or 20 at a time |
| Readings | Total energy, momentum and charge, and how many collisions, decays, annihilations and pairs there have been |

Loading a preset resets everything except the Add particles settings, camera rotation and whether photons are shown.

## Particles

| Particle | Mass (MeV) | Charge | Lifetime here | Real lifetime | Decays to |
|---|---|---|---|---|---|
| Electron, positron | 0.511 | −1, +1 | stable | stable | |
| Muon, anti-muon | 105.66 | −1, +1 | 3.0 | 2.2 µs | electron (or positron) and two neutrinos |
| Charged pions π⁺, π⁻ | 139.57 | +1, −1 | 1.2 | 26 ns | anti-muon (or muon) and a neutrino |
| Neutral pion π⁰ | 134.98 | 0 | 0.05 | 8 × 10⁻¹⁷ s | two photons |
| Proton, antiproton | 938.27 | +1, −1 | stable | stable | |
| Neutron | 939.57 | 0 | 20 | about 15 minutes | proton, electron and antineutrino |
| Photon | 0 | 0 | stable | stable | |
| Neutrinos (electron and muon types) | 0 | 0 | stable | stable | |

Lifetimes here are averages in simulation time units, measured in the particle's own rest frame. At the default settings, one frame advances time by 0.03 units.

## How it works

Every substep has three parts:

1. **Move:** fields and forces change each particle's momentum, then its position.
2. **Walls:** particles that reach the edge of the box are reflected, wrapped around or removed.
3. **Interact:** the code checks for decays, then collisions, then pair creation.

| Part | Choice | Code |
|---|---|---|
| Motion in E and B fields | Relativistic Boris method | `Sim.substep` in `src/physics.py` |
| Coulomb and gravity | Direct sum over all pairs, softened at short range | `Sim.pair_force` |
| Finding collisions | k-d tree (SciPy) | `Sim.interactions` |
| Decay and collision products | Two-body splitting in the rest frame, repeated for three or more products, then a Lorentz boost | `decay_products` |
| Drawing | OpenGL through ModernGL: instanced spheres, glow sprites and fading trails | `src/render.py` |
| Interface | Dear ImGui | `src/app.py` |

### Main equations

Momentum $\mathbf{q}$ is stored as momentum times the speed of light, so energy, mass and momentum are all in GeV. $C$ is the adjustable speed of light, and $Q$ is the charge.

**Energy and velocity:**

$$
E = \sqrt{|\mathbf{q}|^2 + M^2}, \qquad \mathbf{v} = C\frac{\mathbf{q}}{E}
$$

No particle can exceed $C$, however much energy it has.

**Motion in fields.** $\mathbf{F}$ is the Coulomb and gravity force from the other particles:

$$
\frac{d\mathbf{q}}{dt} = C\left(Q\mathbf{E} + \mathbf{F}\right) + \frac{C^2 Q}{E}\mathbf{q} \times \mathbf{B}
$$

The Boris method applies half of the first term, rotates the momentum around $\mathbf{B}$, then applies the other half. The magnetic part is a pure rotation, so it cannot add or remove energy.

**Decay.** Each unstable particle gets a random lifetime from an exponential distribution. Its clock runs slowly when it moves fast:

$$
d\tau = \frac{dt}{\gamma}, \qquad \gamma = \frac{E}{M}
$$

**Products.** When a system of mass $M$ splits into masses $m_1$ and $m_2$, both leave with the same momentum in opposite directions, in a random direction in the rest frame:

$$
q^{\ast} = \frac{\sqrt{\left[M^2 - (m_1 + m_2)^2\right]\left[M^2 - (m_1 - m_2)^2\right]}}{2M}
$$

The products are then boosted back to the box's frame. In a collision or annihilation, the two colliding particles together play the role of the parent.

### What happens when particles meet

| Event | Rule |
|---|---|
| Electron + positron | Two photons. With enough energy, a muon pair instead, half of the time |
| Proton + antiproton | 3 to 8 pions with total charge zero |
| Two protons or neutrons at high energy | With the chosen inelastic probability (default 0.9), both survive and up to 10 pions are created |
| Any other pair of solid particles | Elastic bounce, worked out in the centre-of-momentum frame |
| Photon near a charged particle heavier than an electron | May turn into an electron-positron pair. The heavy particle absorbs the leftover momentum |

Photons and neutrinos pass through everything, apart from pair creation.

## Validation

`src/test_physics.py` checks that decays and collisions conserve energy, momentum, charge and baryon number, along with the walls, the beams and the Speed slider. It takes about a second:

```bash
.venv/bin/python src/test_physics.py
```

The numbers below come from longer one-off scripts that ran the physics code without the graphics. Those are not in this repository.

**Conservation in single events.** Each row shows the largest error found, relative to the total energy of the event:

| Event | Events tested | Largest error |
|---|---|---|
| Decays, all six kinds, parent momentum of about 0.01 to 100 GeV | 12,000 | 1.4 × 10⁻⁹ |
| Elastic collisions | 6,816 | 7 × 10⁻¹³ |
| Inelastic collisions | 1,184 | 3 × 10⁻¹⁴ |
| Annihilations | 4,000 | 7 × 10⁻¹⁴ |

**Pair creation is slightly different.** Momentum is conserved, but the small recoil energy of the heavy particle is not subtracted from the pair. For photons up to 5 GeV near a proton at rest, the energy error was at most 0.0035% of the photon's energy.

**Magnetic orbits.** A charged particle moving across a magnetic field should follow a circle of radius $r = |\mathbf{q}| / (C|Q|B)$. With 1 GeV of kinetic energy and the B slider at 3 (the slider value is multiplied by 0.03 to get $B$):

| Particle | Exact radius | Simulated radius |
|---|---|---|
| Electron | 0.9264 | 0.9283 (+0.21%) |
| Muon | 1.0191 | 1.0208 (+0.17%) |
| Proton | 1.5704 | 1.5713 (+0.06%) |

**Time dilation.** The average lifetime of 2,400 muons at each speed should be γ times the lifetime at rest:

| γ | 1 | 2 | 5 | 20 |
|---|---|---|---|---|
| Expected | 3.00 | 6.00 | 15.0 | 60.0 |
| Simulated | 3.02 | 5.96 | 14.8 | 60.4 |

**Whole presets.** Over 600 frames of presets 1 to 7, total energy changed by at most 0.0024%, and total charge and baryon number did not change. N-body behaves differently, as explained under [Limitations](#limitations).

## Performance

Time to calculate one frame (three substeps) on an Apple M4, without drawing. A 60 Hz display allows about 16.7 ms per frame:

| Particles | Collisions only | With Coulomb forces |
|---|---|---|
| 500 | 0.5 ms | 2.4 ms |
| 900 | 0.9 ms | 7.2 ms |
| 2,500 (the maximum) | 3.4 ms | not calculated above 900 |

Presets 1 to 7 took between 0.5 and 1.5 ms per frame on average. The physics runs on the CPU with NumPy. Only the drawing uses the GPU.

## What is real and what is not

| Realistic | Simplified |
|---|---|
| Masses and charges | Lifetimes, which are changed so that decays can be seen |
| Relativistic motion and time dilation | Particle sizes. Particles collide when their spheres overlap, not according to measured cross sections |
| Energy, momentum, charge and baryon number bookkeeping | Which products appear and how many, which follow simple random rules |
| Main decay of each unstable particle | Angles and energies of the products, which ignore spin and the details of the forces |

Neutrinos are treated as massless, and quarks and gluons are not simulated.

## Limitations

- **Coulomb and gravity switch off above 900 particles.** This keeps the program responsive. A message appears while they are off.
- **The N-body preset soon stops being an N-body simulation.** Gravity pulls the particles together so hard that they collide and shower. In my test there were more than 900 particles after about 15 frames, so gravity switched off. The total energy under Readings also rises sharply, because it does not count gravitational energy.
- **There can be at most 2,500 particles.** New ones above the limit are dropped, which breaks conservation. N-body reaches this limit.
- **Simulation speed follows the frame rate.** Each drawn frame advances time by a fixed amount, so the simulation runs faster on a 120 Hz screen than on a 60 Hz one.
- **A long timestep misses collisions.** If you raise Timestep, fast particles can jump past each other, and photons get fewer chances to create pairs. The Speed slider avoids this by calculating more substeps above 1×, so 3× takes about three times as much computing.
- **Walls and outside fields change the totals.** Reflecting walls change total momentum, absorbing walls remove particles, and electric fields add or remove energy.
- **Runs are not repeatable.** The random numbers are different every time.

## Repository layout

```
run.sh                 starts the simulator, installing it first if needed
install.sh             sets up .venv and installs the packages
src/
  app.py               window, interface and screenshots
  physics.py           motion, forces, decays, collisions and pair creation
  particles.py         particle table: masses, charges, lifetimes, colours and decays
  presets.py           default settings and the nine presets
  render.py            OpenGL drawing
  test_physics.py      checks of the physics
  requirements.txt     Python packages
  shots/               screenshots used on this page
```

**To add a particle**, add a row to `_TABLE` in `src/particles.py` and its name to the list of constants below it, in the same order. If it is unstable, also add its products to `DECAYS`.

**To add a preset**, write a function in `src/presets.py` that takes `(sim, S)` and add it to `PRESETS` with a name and a short description. It appears in the preset row automatically, but only the first nine get a number key.

## References

1. J. P. Boris, "Relativistic plasma simulation: optimization of a hybrid code", *Proceedings of the Fourth Conference on Numerical Simulation of Plasmas*, Naval Research Laboratory, 1970, pp. 3-67.
2. S. Navas et al. (Particle Data Group), "Review of Particle Physics", *Physical Review D* 110, 030001, 2024.

## License

[MIT](LICENSE)
