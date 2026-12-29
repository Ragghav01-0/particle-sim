#!/usr/bin/env python3
"""Particle physics sandbox. Run:  ./run.sh"""
import argparse
import ctypes
import os
import struct
import sys
import time
import zlib

import imgui_bundle  # before glfw: it makes glfw use its own copy of the library
import glfw
import moderngl
import numpy as np
from imgui_bundle import imgui

import particles as P
from physics import MAXPAIR, Sim
from presets import PRESETS, Settings, apply_preset
from render import Renderer

KEYS = {imgui.Key.space: "pause", imgui.Key.n: "next", imgui.Key.y: "photons",
        imgui.Key.c: "clear", imgui.Key.h: "hide", imgui.Key.escape: "quit"}
PRESET_KEYS = {getattr(imgui.Key, f"_{i + 1}"): i for i in range(min(len(PRESETS), 9))}

# interface colours are neutral: strong colour is kept for the particles
TEXT, DIM = imgui.ImVec4(0.90, 0.91, 0.93, 1.0), imgui.ImVec4(0.60, 0.63, 0.68, 1.0)
WHITE, CLEAR = imgui.ImVec4(1, 1, 1, 1), imgui.ImVec4(0, 0, 0, 0)
MARGIN = 36
MIN_SIZE = 1100, 680  # below this the parts of the interface would overlap
OVERLAY = (imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_background
           | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.always_auto_resize
           | imgui.WindowFlags_.no_bring_to_front_on_focus)
FONTS = {}


def parse_args():
    ap = argparse.ArgumentParser(prog="run.sh", description="Particle physics sandbox")
    ap.add_argument("--preset", default="4", metavar="NUMBER", help=f"preset to start with, 1 to {len(PRESETS)}")
    ap.add_argument("--shot", nargs=2, metavar=("FILE", "FRAMES"),
                    help="save a PNG after this many frames, without showing a window")
    args = ap.parse_args()
    args.preset = args.preset[:1]  # "4", or an older name such as "4 LHC"
    if args.preset not in tuple("123456789"[:len(PRESETS)]):
        ap.error(f"--preset takes a number from 1 to {len(PRESETS)}")
    if args.shot and not args.shot[1].isdecimal():
        ap.error("--shot takes a file name and a number of frames")
    return args


def write_png(path, rgb, w, h):
    raw = b"".join(b"\x00" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")
    open(path, "wb").write(png)


def row(label, value):
    imgui.text(label)
    imgui.same_line(imgui.get_cursor_pos_x() + imgui.get_content_region_avail().x - imgui.calc_text_size(value).x)
    imgui.text_disabled(value)


def slider(label, v, lo, hi, digits=2, log=False, unit=""):
    """Label and value on one line, with a thin track below."""
    row(label, f"{v:,.{digits}f}{unit}")
    width = imgui.get_content_region_avail().x
    p = imgui.get_cursor_screen_pos()
    y = p.y + 8
    imgui.get_window_draw_list().add_line(
        imgui.ImVec2(p.x + 2, y), imgui.ImVec2(p.x + width - 2, y),
        imgui.color_convert_float4_to_u32(imgui.ImVec4(0.21, 0.23, 0.28, 1)), 3.0)
    for c in (imgui.Col_.frame_bg, imgui.Col_.frame_bg_hovered, imgui.Col_.frame_bg_active):
        imgui.push_style_color(c, CLEAR)
    imgui.push_style_var(imgui.StyleVar_.frame_padding, imgui.ImVec2(0, 0))
    imgui.push_font(None, 14.0)  # sets the height of the handle
    imgui.set_next_item_width(width)
    changed, new = imgui.slider_float(f"##{label}", v, lo, hi, "",
                                      imgui.SliderFlags_.always_clamp | (imgui.SliderFlags_.logarithmic if log else 0))
    imgui.pop_font()
    imgui.pop_style_var()
    imgui.pop_style_color(3)
    imgui.dummy(imgui.ImVec2(0, 3))
    # round to what is shown, so that a field reading 0.00 really is off
    return round(new, digits) + 0.0 if changed else v


def choice(label, k, options):
    imgui.text(label)
    imgui.set_next_item_width(-1)
    k = imgui.combo(f"##{label}", int(k), options)[1]
    imgui.dummy(imgui.ImVec2(0, 3))
    return int(k)


def load_style():
    fonts = os.path.join(os.path.dirname(imgui_bundle.__file__), "assets", "fonts", "Roboto")
    for name in ("Regular", "Bold"):  # the first one loaded is the default
        FONTS[name] = imgui.get_io().fonts.add_font_from_file_ttf(os.path.join(fonts, f"Roboto-{name}.ttf"), 16.0)
    imgui.style_colors_dark()
    st = imgui.get_style()
    st.window_rounding, st.frame_rounding, st.grab_rounding = 8.0, 5.0, 5.0
    st.window_border_size = 0.0
    st.grab_min_size, st.scrollbar_size = 10.0, 8.0
    st.frame_padding = imgui.ImVec2(12, 6)
    C = imgui.Col_
    for col, rgba in {
            C.text: (0.90, 0.91, 0.93, 1), C.text_disabled: (0.60, 0.63, 0.68, 1),
            C.window_bg: (0.055, 0.063, 0.082, 0.94), C.popup_bg: (0.08, 0.09, 0.115, 1),
            C.title_bg: (0.055, 0.063, 0.082, 1), C.title_bg_active: (0.055, 0.063, 0.082, 1),
            C.frame_bg: (0.13, 0.145, 0.18, 1), C.frame_bg_hovered: (0.17, 0.19, 0.23, 1),
            C.frame_bg_active: (0.20, 0.22, 0.27, 1), C.slider_grab: (0.72, 0.74, 0.78, 1),
            C.slider_grab_active: (1, 1, 1, 1), C.check_mark: (0.90, 0.91, 0.93, 1),
            C.checkbox_selected_bg: (0.13, 0.145, 0.18, 1),
            C.button: (0.106, 0.122, 0.153, 1), C.button_hovered: (0.17, 0.19, 0.23, 1),
            C.button_active: (0.23, 0.255, 0.31, 1), C.header: (0.17, 0.19, 0.23, 1),
            C.header_hovered: (0.20, 0.22, 0.27, 1), C.header_active: (0.23, 0.255, 0.31, 1),
            C.separator: (0.16, 0.175, 0.21, 1), C.scrollbar_bg: (0, 0, 0, 0), C.nav_cursor: (0.90, 0.91, 0.93, 1)}.items():
        st.set_color_(col, imgui.ImVec4(*rgba))


def overlay(name, x, y, px=0.0, py=0.0, flags=0):
    """Begin a see-through window whose (px, py) corner stays at (x, y)."""
    imgui.set_next_window_pos(imgui.ImVec2(x, y), 0, imgui.ImVec2(px, py))
    imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(0, 0))
    imgui.begin(name, None, OVERLAY | flags)
    imgui.pop_style_var()


def draw_title(preset):
    name, about, _ = PRESETS[preset]
    overlay("##title", MARGIN, 30, flags=imgui.WindowFlags_.no_inputs)
    imgui.push_font(FONTS["Bold"], 28.0)
    imgui.text(name)
    imgui.pop_font()
    imgui.text_disabled(about)
    imgui.end()


def draw_key(sim, wh):
    """Colour key: the particles in the box now, with neutrinos on one row."""
    counts = np.bincount(sim.t, minlength=len(P.NAMES))
    rows = [(P.NAMES[i], P.COLOR[i], c) for i, c in enumerate(counts) if c and i not in P.NEUTRINOS]
    if counts[P.NEUTRINOS].any():
        rows.append(("Neutrinos", P.COLOR[P.NU_MU], counts[P.NEUTRINOS].sum()))
    overlay("##key", MARGIN, wh - 92, py=1.0, flags=imgui.WindowFlags_.no_inputs)
    for name, rgb, c in rows:
        p = imgui.get_cursor_screen_pos()
        imgui.get_window_draw_list().add_circle_filled(
            imgui.ImVec2(p.x + 5, p.y + imgui.get_text_line_height() / 2), 5,
            imgui.color_convert_float4_to_u32(imgui.ImVec4(*rgb, 1)))
        imgui.dummy(imgui.ImVec2(10, 0))
        imgui.same_line(0, 12)
        imgui.text(name)
        count = str(c)
        imgui.same_line(170 - imgui.calc_text_size(count).x)
        imgui.text_disabled(count)
    imgui.end()


def draw_details(sim, k):
    """Card about particle number k."""
    t = int(sim.t[k])
    E, M = float(sim.energy()[k]), P.MASS[t]
    imgui.set_next_window_pos(imgui.ImVec2(MARGIN, 106))
    imgui.set_next_window_size(imgui.ImVec2(270, 0))
    imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(18, 14))
    imgui.begin("##details", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.no_inputs)
    imgui.pop_style_var()
    p = imgui.get_cursor_screen_pos()
    imgui.get_window_draw_list().add_circle_filled(
        imgui.ImVec2(p.x + 5, p.y + imgui.get_text_line_height() / 2), 5,
        imgui.color_convert_float4_to_u32(imgui.ImVec4(*P.COLOR[t], 1)))
    imgui.dummy(imgui.ImVec2(10, 0))
    imgui.same_line(0, 12)
    imgui.push_font(FONTS["Bold"], 16.0)
    imgui.text(P.NAMES[t])
    imgui.pop_font()
    imgui.dummy(imgui.ImVec2(0, 2))
    row("Total energy", f"{E:,.4f} GeV")
    row("Kinetic energy", f"{E - M:,.4f} GeV")
    row("Mass", f"{M * 1000:,.3f} MeV")
    row("Charge", f"{int(P.CHARGE[t]):+d}" if P.CHARGE[t] else "0")
    if M:
        # rounded down: a particle with mass never quite reaches 1
        row("Speed", f"{np.floor(np.linalg.norm(sim.q[k]) / E * 1e6) / 1e6:.6f} c")
        row("Clock slowed by", f"{E / M:,.2f}×")
    else:
        row("Speed", "1 c")
    row("Lifetime left", f"{max(sim.tau[k], 0):.2f}" if np.isfinite(P.TAU[t]) else "Stable")
    row("Position", "{:.1f}, {:.1f}, {:.1f}".format(*sim.x[k]))
    imgui.end()


def draw_message(text, ww, wh):
    imgui.set_next_window_pos(imgui.ImVec2(ww / 2, wh - 92), 0, imgui.ImVec2(0.5, 1))
    imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(16, 9))
    imgui.begin("##message", None, imgui.WindowFlags_.no_decoration | imgui.WindowFlags_.no_move
                | imgui.WindowFlags_.no_saved_settings | imgui.WindowFlags_.no_inputs
                | imgui.WindowFlags_.always_auto_resize | imgui.WindowFlags_.no_focus_on_appearing)
    imgui.pop_style_var()
    imgui.text(text)
    imgui.end()


def draw_top_bar(ww, n, paused, controls):
    """Returns the new (paused, controls)."""
    overlay("##top", ww - MARGIN, 30, px=1.0)
    imgui.align_text_to_frame_padding()
    imgui.text_disabled(f"{n:,} particle{'' if n == 1 else 's'}")
    imgui.same_line(0, 24)
    imgui.text_disabled(f"{imgui.get_io().framerate:.0f} FPS")
    imgui.same_line(0, 24)
    if imgui.button("Resume" if paused else "Pause", imgui.ImVec2(84, 0)):
        paused = not paused
    imgui.same_line(0, 10)
    if imgui.button("Hide controls" if controls else "Controls", imgui.ImVec2(120, 0)):
        controls = not controls
    imgui.end()
    return paused, controls


def draw_presets(ww, wh, current):
    """Row of presets along the bottom edge. Returns the one clicked, or None."""
    clicked = None
    pad = 8
    labels = [f"{i + 1}  {p[0]}" for i, p in enumerate(PRESETS)]
    imgui.push_font(FONTS["Bold"], 16.0)  # bold widths, so selecting one never moves the rest
    widths = [imgui.calc_text_size(s).x + 2 * pad for s in labels]
    imgui.pop_font()
    room = ww - 2 * MARGIN + 2 * pad
    gap = max((room - sum(widths)) / (len(labels) - 1), 0)
    overlay("##presets", MARGIN - pad, wh - 24, py=1.0)
    p = imgui.get_cursor_screen_pos()
    imgui.push_style_var(imgui.StyleVar_.frame_padding, imgui.ImVec2(0, 6))
    imgui.push_style_color(imgui.Col_.button, CLEAR)
    for i, s in enumerate(labels):
        if i:
            imgui.same_line(0, gap)
        imgui.push_font(FONTS["Bold" if i == current else "Regular"], 16.0)
        imgui.push_style_color(imgui.Col_.text, WHITE if i == current else DIM)
        if imgui.button(s, imgui.ImVec2(widths[i], 0)):
            clicked = i
        imgui.pop_style_color()
        imgui.pop_font()
    imgui.pop_style_color()
    imgui.pop_style_var()
    imgui.end()
    line = imgui.color_convert_float4_to_u32(imgui.ImVec4(0.16, 0.175, 0.21, 1))
    imgui.get_background_draw_list().add_line(imgui.ImVec2(MARGIN, p.y - 10), imgui.ImVec2(ww - MARGIN, p.y - 10), line)
    return clicked


def fields_section(S, sim):
    for name, F in (("Magnetic", S.B), ("Electric", S.E)):
        for i, ax in enumerate("xyz"):
            F[i] = slider(f"{name} field, {ax}", F[i], -5.0, 5.0)


def forces_section(S, sim):
    S.coulomb = slider("Coulomb force", S.coulomb, 0.0, 30.0)
    S.gravity = slider("Gravity", S.gravity, 0.0, 10.0)


def interactions_section(S, sim):
    S.pair_thr = slider("Pair creation threshold", S.pair_thr, 1.1, 200.0, 1, log=True, unit=" MeV")
    S.pair_prob = slider("Pair creation chance", S.pair_prob, 0.0, 0.3, 3)
    S.inel_prob = slider("Inelastic collision chance", S.inel_prob, 0.0, 1.0)


def time_section(S, sim):
    S.time_x = slider("Speed", S.time_x, 0.0, 3.0, unit="×")
    S.dt = slider("Timestep", S.dt, 0.001, 0.03, 4)
    S.substeps = int(slider("Substeps per frame", S.substeps, 1, 8, 0))
    S.C = slider("Speed of light", S.C, 3.0, 60.0, 1)


def view_section(S, sim):
    S.bmode = choice("Walls", S.bmode, ["Reflect", "Wrap around", "Absorb"])
    S.size = slider("Box size", S.size, 6.0, 50.0, 1)
    S.psize = slider("Particle size", S.psize, 0.05, 0.6)
    S.trail = int(slider("Trail length", S.trail, 2, 96, 0))
    S.auto_orbit = slider("Camera rotation", S.auto_orbit, 0.0, 0.5)
    S.show_photons = imgui.checkbox("Show photons", S.show_photons)[1]


def add_section(S, sim):
    S.spawn_type = choice("Particle", S.spawn_type, P.NAMES)
    S.spawn_ke = slider("Kinetic energy", S.spawn_ke, 0.001, 1000.0, 3, log=True, unit=" GeV")
    S.spread = slider("Spread", S.spread, 0.0, 1.0)
    w = imgui.ImVec2((imgui.get_content_region_avail().x - 2 * imgui.get_style().item_spacing.x) / 3, 0)
    for label, count in (("Add 1", 1), ("Add 20", 20)):
        if imgui.button(label, w):
            sim.spawn(S.spawn_type, np.array([-0.85 * S.size, 0.0, 0.0]), [1, 0, 0], S.spawn_ke, count, S.spread)
        imgui.same_line()
    if imgui.button("Clear all", w):
        sim.clear()


def readings_section(S, sim):
    E, q = sim.total_four_momentum()
    row("Total energy", f"{E:,.1f} GeV")
    row("Kinetic energy", f"{sim.kinetic_energy():,.1f} GeV")
    row("Total momentum", f"{np.linalg.norm(q):,.1f} GeV/c")
    row("Total charge", f"{int(P.CHARGE[sim.t].sum()):+d}")
    for key, label in (("collisions", "Elastic collisions"), ("inelastic", "Inelastic collisions"), ("decays", "Decays"),
                       ("annihilations", "Annihilations"), ("pairs", "Pairs created")):
        row(label, f"{sim.stats[key]:,}")
    row("Simulation time", f"{sim.time:,.1f}")
    row("Frames simulated", f"{sim.steps:,}")


SECTIONS = {"Fields": fields_section, "Forces": forces_section, "Interactions": interactions_section,
            "Time": time_section, "Box and view": view_section, "Add particles": add_section,
            "Readings": readings_section}


def draw_controls(S, sim, ww, wh, section):
    """Panel with one section open at a time. Returns the open section, or None."""
    top = 76
    imgui.set_next_window_pos(imgui.ImVec2(ww - MARGIN, top), 0, imgui.ImVec2(1, 0))
    imgui.set_next_window_size_constraints(imgui.ImVec2(320, 0), imgui.ImVec2(320, max(wh - top - 80, 120)))
    imgui.push_style_var(imgui.StyleVar_.window_padding, imgui.ImVec2(20, 10))
    imgui.begin("##controls", None, imgui.WindowFlags_.no_title_bar | imgui.WindowFlags_.no_resize
                | imgui.WindowFlags_.no_move | imgui.WindowFlags_.no_saved_settings
                | imgui.WindowFlags_.always_auto_resize)
    imgui.pop_style_var()
    opened = section
    for k, (name, body) in enumerate(SECTIONS.items()):
        if k:
            imgui.separator()
        p, width = imgui.get_cursor_screen_pos(), imgui.get_content_region_avail().x
        imgui.push_style_var(imgui.StyleVar_.selectable_text_align, imgui.ImVec2(0, 0.5))
        imgui.push_font(FONTS["Bold" if name == section else "Regular"], 16.0)
        if imgui.selectable(name, False, 0, imgui.ImVec2(0, 32))[0]:
            opened = None if name == section else name
        imgui.pop_font()
        imgui.pop_style_var()
        # plus or minus sign at the right edge
        d, x, y = imgui.get_window_draw_list(), p.x + width - 8, p.y + 16
        col = imgui.color_convert_float4_to_u32(DIM)
        d.add_line(imgui.ImVec2(x - 5, y), imgui.ImVec2(x + 5, y), col, 1.5)
        if name != section:
            d.add_line(imgui.ImVec2(x, y - 5), imgui.ImVec2(x, y + 5), col, 1.5)
        else:
            imgui.dummy(imgui.ImVec2(0, 2))
            body(S, sim)
            imgui.dummy(imgui.ImVec2(0, 8))
    imgui.end()
    return opened


def selectable(sim, S):
    """Indices of the particles that are drawn, and so can be selected."""
    return np.flatnonzero(S.show_photons | (sim.t != P.PHOTON))


def main():
    args = parse_args()
    if not glfw.init():
        sys.exit("glfw init failed")
    glfw.window_hint(glfw.CONTEXT_VERSION_MAJOR, 3)
    glfw.window_hint(glfw.CONTEXT_VERSION_MINOR, 3)
    glfw.window_hint(glfw.OPENGL_PROFILE, glfw.OPENGL_CORE_PROFILE)
    glfw.window_hint(glfw.OPENGL_FORWARD_COMPAT, True)
    glfw.window_hint(glfw.SAMPLES, 4)
    if args.shot:
        glfw.window_hint(glfw.VISIBLE, False)
    w, h = 1600, 1000
    if not args.shot:  # fit smaller screens, leaving room for the title bar
        _, _, sw, sh = glfw.get_monitor_workarea(glfw.get_primary_monitor())
        w, h = min(w, sw), min(h, sh - 30)
    win = glfw.create_window(w, h, "Particle Sandbox", None, None)
    if not win:
        sys.exit("could not create window")
    glfw.set_window_size_limits(win, *MIN_SIZE, glfw.DONT_CARE, glfw.DONT_CARE)
    glfw.make_context_current(win)
    glfw.swap_interval(1)

    ctx = moderngl.create_context()
    imgui.create_context()
    io = imgui.get_io()
    io.set_ini_filename(None)  # panels have fixed places, so there is no layout to save
    io.config_flags |= imgui.ConfigFlags_.nav_enable_keyboard
    load_style()
    imgui.backends.glfw_init_for_opengl(ctypes.cast(win, ctypes.c_void_p).value, True)
    imgui.backends.opengl3_init("#version 150")

    S = Settings()
    sim = Sim(S)
    preset = int(args.preset) - 1
    apply_preset(preset, sim, S)
    rend = Renderer(ctx)
    cam = {"yaw": 0.6, "pitch": 0.35, "dist": 52.0}
    paused = controls = False
    sel = None
    section = "Fields"
    hidden = None  # when the interface was hidden
    last_t = time.time()
    frame = 0
    drag_start = None

    while not glfw.window_should_close(win):
        glfw.poll_events()
        imgui.backends.opengl3_new_frame()
        imgui.backends.glfw_new_frame()
        # read before new_frame, which closes a drop-down on Esc
        popup = imgui.is_popup_open("", imgui.PopupFlags_.any_popup)
        imgui.new_frame()
        fbw, fbh = glfw.get_framebuffer_size(win)
        ww, wh = glfw.get_window_size(win)

        # ---- keys
        if not io.want_text_input and not popup:
            for k, act in KEYS.items():
                if imgui.is_key_pressed(k, False):
                    if act == "pause":
                        # with a button highlighted by the arrow keys, space presses that button
                        paused = paused if io.nav_visible else not paused
                    elif act == "next":
                        ids = selectable(sim, S)
                        later = ids[ids > (-1 if sel is None else sel)]
                        sel = int((later if len(later) else ids)[0]) if len(ids) else None
                    elif act == "photons":
                        S.show_photons = not S.show_photons
                    elif act == "clear":
                        sim.clear()
                        sel = None
                    elif act == "hide":
                        hidden = time.time() if hidden is None else None
                    elif act == "quit":
                        glfw.set_window_should_close(win, True)
            for k, i in PRESET_KEYS.items():
                if imgui.is_key_pressed(k, False):
                    preset = i
                    apply_preset(preset, sim, S)
                    sel = None

        # ---- mouse camera + picking
        if not io.want_capture_mouse:
            if io.mouse_down[0]:
                cam["yaw"] -= io.mouse_delta.x * 0.006
                cam["pitch"] = float(np.clip(cam["pitch"] + io.mouse_delta.y * 0.006, -1.5, 1.5))
            cam["dist"] = float(np.clip(cam["dist"] * (1 - io.mouse_wheel * 0.08), 8, 300))
            if imgui.is_mouse_clicked(0):
                drag_start = (io.mouse_pos.x, io.mouse_pos.y)
            if imgui.is_mouse_released(0) and drag_start is not None:
                moved = abs(io.mouse_pos.x - drag_start[0]) + abs(io.mouse_pos.y - drag_start[1])
                ids = selectable(sim, S)
                if moved < 4 and len(ids):
                    pts, ok = rend.project(sim.x[ids], (ww, wh))
                    d = np.linalg.norm(pts - np.array([io.mouse_pos.x, io.mouse_pos.y]), axis=1)
                    d[~ok] = 1e9
                    k = int(np.argmin(d))
                    sel = int(ids[k]) if d[k] < 25 else None
                drag_start = None
        else:
            drag_start = None
        if not io.mouse_down[0]:
            cam["yaw"] += S.auto_orbit * (time.time() - last_t)
        last_t = time.time()

        # ---- simulate
        if not paused:
            picked = None if sel is None else sim.id[sel]
            sim.step()
            if sel is not None:  # follow the particle: its place in the arrays can change
                k = np.flatnonzero(sim.id == picked)
                sel = int(k[0]) if len(k) else None
            sim.record_trails()
        n = len(sim.t)

        # ---- UI
        if hidden is None:
            paused, controls = draw_top_bar(ww, n, paused, controls)
            clicked = draw_presets(ww, wh, preset)
            if clicked is not None:
                preset, sel = clicked, None
                apply_preset(preset, sim, S)
            draw_title(preset)
            draw_key(sim, wh)
            if controls:
                section = draw_controls(S, sim, ww, wh, section)
            n = len(sim.t)
            if sel is not None and sel not in selectable(sim, S):  # cleared, or photons were hidden
                sel = None
            if sel is not None:
                draw_details(sim, sel)
            forces = [f for f, on in (("Coulomb force", S.coulomb), ("gravity", S.gravity)) if on]
            if forces and n > MAXPAIR:
                text = " and ".join(forces)
                draw_message(f"{text[0].upper()}{text[1:]} off: more than {MAXPAIR} particles", ww, wh)
        elif time.time() - hidden < 2.5:
            draw_message("Press H to show the interface", ww, wh)

        # ---- draw
        imgui.render()
        rend.draw(sim, S, cam, (fbw, fbh), sel)
        dd = imgui.get_draw_data()
        imgui.backends.opengl3_render_draw_data(dd)

        frame += 1
        if args.shot and frame >= int(args.shot[1]):
            data = ctx.screen.read(viewport=(0, 0, fbw, fbh), components=3, alignment=1)
            rows = [data[y * fbw * 3:(y + 1) * fbw * 3] for y in range(fbh)][::-1]
            write_png(args.shot[0], b"".join(rows), fbw, fbh)
            print("saved", args.shot[0], fbw, fbh, "particles:", n, sim.stats)
            break
        glfw.swap_buffers(win)

    imgui.backends.opengl3_shutdown()
    imgui.backends.glfw_shutdown()
    imgui.destroy_context()
    glfw.terminate()


if __name__ == "__main__":
    main()
