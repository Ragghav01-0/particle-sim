# Particle sandbox

Real-time 3D particle-physics toy: relativistic particles in E/B fields, elastic and
inelastic collisions, decays with time dilation, pair creation, annihilation.
Energy and momentum are conserved exactly in every decay/collision/annihilation
(pair creation hands the momentum mismatch to the nucleus). Lifetimes and cross
sections are stylised, so this is a toy, not a QFT simulation.

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python app.py [--preset "4 LHC"]

Keys: 1-9,0 presets | space pause | N next particle | click to inspect | Y photons | C clear | Esc quit
Mouse: drag to orbit, scroll to zoom.
