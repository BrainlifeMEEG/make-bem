"""
app-bem-v2: Compute BEM (Boundary Element Model) from FreeSurfer output.

Inputs : FreeSurfer subject directory (from recon-all).
Outputs: meg.fif (BEM conductor model for forward modelling).
"""

import os
import sys
import numpy as np

# Set up FreeSurfer environment (same as sourcing SetUpFreeSurfer.sh)
if not os.environ.get('FREESURFER_HOME'):
    os.environ['FREESURFER_HOME'] = '/usr/local/freesurfer'
fs_home = os.environ['FREESURFER_HOME']
os.environ['PATH'] = os.path.join(fs_home, 'bin') + ':' + os.environ.get('PATH', '')

# Resolve brainlife_utils — try local copy first, then parent monorepo
app_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(app_dir)
for search_path in [app_dir, parent_dir]:
    if os.path.isdir(os.path.join(search_path, 'brainlife_utils')):
        sys.path.insert(0, search_path)
        break

from brainlife_utils import (
    setup_matplotlib_backend,
    load_config,
    ensure_output_dirs,
    add_info_to_product,
    add_image_to_product,
    create_product_json,
    exit_with_error,
)

setup_matplotlib_backend()
import matplotlib.pyplot as plt

import mne

mne.set_log_level('WARNING')

# == SETUP ==
ensure_output_dirs('out_dir', 'out_figs', 'out_report')
product_items = []

# == LOAD CONFIG ==
config = load_config()

# == RESOLVE FREESURFER DIRECTORY ==
fs_path      = config.get('freesurfer') or config.get('output')
subjects_dir = config.get('subjects_dir')
subject      = config.get('subject')

if fs_path and os.path.isdir(fs_path):
    fs_path = os.path.abspath(fs_path)
    if not subjects_dir:
        subjects_dir = os.path.dirname(fs_path)
    if not subject:
        subject = os.path.basename(fs_path)

if not subjects_dir or not subject:
    add_info_to_product(
        product_items,
        "FATAL: No FreeSurfer directory found. "
        "Set 'freesurfer' in config.json to the subject's FreeSurfer directory.",
        "error"
    )
    create_product_json(product_items)
    sys.exit(1)

if not os.path.isdir(os.path.join(subjects_dir, subject)):
    add_info_to_product(
        product_items,
        f"FATAL: FreeSurfer subject directory not found: "
        f"{os.path.join(subjects_dir, subject)}",
        "error"
    )
    create_product_json(product_items)
    sys.exit(1)

add_info_to_product(product_items, f"Subject: {subject}", "info")

# == PARAMETERS ==
n_layers_raw = config.get('n_layers') or '3'
try:
    n_layers = int(n_layers_raw)
except (TypeError, ValueError):
    add_info_to_product(
        product_items,
        f"FATAL: n_layers must be 1 or 3 (got {n_layers_raw!r}). "
        "Use 3 for EEG or combined MEG+EEG, 1 for MEG-only.",
        "error"
    )
    create_product_json(product_items)
    sys.exit(1)

ico_raw = config.get('ico')
if ico_raw in (None, '', 'None', 'none'):
    ico = None
else:
    try:
        ico = int(ico_raw)
    except (TypeError, ValueError):
        add_info_to_product(
            product_items,
            f"FATAL: ico must be an integer (got {ico_raw!r}).",
            "error"
        )
        create_product_json(product_items)
        sys.exit(1)

_fix_raw = config.get('fix_intersections')
if _fix_raw in (None, ''):
    fix_intersections = False
elif str(_fix_raw).strip().lower() in ('true', '1', 'yes'):
    fix_intersections = True
elif str(_fix_raw).strip().lower() in ('false', '0', 'no'):
    fix_intersections = False
else:
    exit_with_error(product_items,
                    f"FATAL: fix_intersections must be true or false (got {_fix_raw!r}).")

_shift_raw = config.get('fix_max_shift_mm')
try:
    fix_max_shift_mm = 3.0 if _shift_raw in (None, '') else float(_shift_raw)
    if not 0 < fix_max_shift_mm <= 10:
        raise ValueError
except (TypeError, ValueError):
    exit_with_error(product_items,
                    f"FATAL: fix_max_shift_mm must be a number in (0, 10] mm (got {_shift_raw!r}).")

_method_raw = config.get('method')
method = 'watershed' if _method_raw in (None, '') else str(_method_raw).strip().lower()
if method not in ('watershed', 'samseg'):
    exit_with_error(product_items,
                    f"FATAL: method must be 'watershed' or 'samseg' (got {_method_raw!r}).")

if n_layers == 3:
    conductivity = (0.3, 0.006, 0.3)
elif n_layers == 1:
    conductivity = (0.3,)
else:
    add_info_to_product(
        product_items,
        f"FATAL: n_layers must be 1 or 3 (got {n_layers}). "
        "Use 3 for EEG or combined MEG+EEG, 1 for MEG-only.",
        "error"
    )
    create_product_json(product_items)
    sys.exit(1)

add_info_to_product(
    product_items,
    f"BEM parameters: {method} surfaces | {n_layers}-layer | ico={ico} | "
    f"conductivity={conductivity} S/m",
    "info"
)

# == WATERSHED BEM SURFACES ==
# make_watershed_bem creates inner_skull.surf, outer_skull.surf, outer_skin.surf
# in {subjects_dir}/{subject}/bem/ (as copies).
# Skip watershed if surfaces already exist.
bem_dir    = os.path.join(subjects_dir, subject, 'bem')
inner_surf = os.path.join(bem_dir, 'inner_skull.surf')
outer_skull_surf = os.path.join(bem_dir, 'outer_skull.surf')
outer_skin_surf  = os.path.join(bem_dir, 'outer_skin.surf')

if n_layers == 3:
    surfaces_exist = (
        os.path.isfile(inner_surf)
        and os.path.isfile(outer_skull_surf)
        and os.path.isfile(outer_skin_surf)
    )
else:
    surfaces_exist = os.path.isfile(inner_surf)

if method == 'samseg':
    pass  # surfaces are always rebuilt from the SAMSEG segmentation below
elif surfaces_exist:
    add_info_to_product(product_items, "BEM surfaces found — skipping watershed step.", "info")
else:
    add_info_to_product(product_items, "Running FreeSurfer watershed BEM...", "info")
    try:
        import subprocess
        subprocess.run(
            ['mne', 'watershed_bem', '-s', subject, '-d', subjects_dir, '-o', '-g'],
            check=True
        )
        add_info_to_product(product_items, "Watershed BEM surfaces created.", "info")
    except Exception as e:
        add_info_to_product(
            product_items,
            f"FATAL: Watershed BEM failed: {e}\n"
            "Ensure FreeSurfer is installed and recon-all has completed.",
            "error"
        )
        create_product_json(product_items)
        sys.exit(1)

# == SAMSEG BEM SURFACES (method = samseg) ==
# The watershed algorithm finds the skin and derives the outer skull from it, so
# its outer skull is often the skin shifted a few mm inward. SAMSEG (FreeSurfer)
# segments the skull and the extra-cerebral soft tissue explicitly, so the three
# surfaces follow tissue boundaries:
#   inner skull = everything inside the skull (brain, CSF, ...)
#   outer skull = inner skull + skull
#   outer skin  = outer skull + extra-cerebral soft tissue and eye fluid
# Each mask is closed, reduced to its largest component and hole-filled. The
# surfaces are an ico-5 sphere whose vertices are moved, along rays from the
# centre of the inner-skull mask, to the outermost voxel of each mask; radii are
# smoothed over neighbouring vertices, and each surface is kept at least
# SAMSEG_MIN_GAP_MM outside the one it encloses, as make_bem_model requires.
SAMSEG_SKULL = 165
SAMSEG_EXTRA = (258, 259)  # Head-ExtraCerebral, Eye-Fluid
SAMSEG_MIN_GAP_MM = 2.0
SAMSEG_STEP_MM, SAMSEG_RMAX_MM = 0.25, 160.0


def _samseg_surfaces(seg_file):
    """Return {name: (rr, tris)} in FreeSurfer surface (tkr) mm, and QC numbers."""
    import nibabel as nib
    from scipy import ndimage as ndi
    from mne.surface import _get_ico_surface
    img = nib.load(seg_file)
    seg = np.asarray(img.dataobj)
    vox2tkr = img.header.get_vox2ras_tkr()

    def ball(r):
        return np.sum((np.indices((2 * r + 1,) * 3) - r) ** 2, 0) <= r * r

    def clean(m, close=2):
        m = ndi.binary_closing(m, ball(close))
        lab, n = ndi.label(m)
        if n == 0:
            return m
        m = lab == (np.argmax(np.bincount(lab.ravel())[1:]) + 1)
        return ndi.binary_fill_holes(m)

    inner = clean((seg > 0) & (seg != SAMSEG_SKULL) & ~np.isin(seg, SAMSEG_EXTRA), close=3)
    outer = clean(inner | (seg == SAMSEG_SKULL))
    skin = clean(outer | np.isin(seg, SAMSEG_EXTRA))
    for name, m in (('inner skull', inner), ('outer skull', outer), ('skin', skin)):
        if not m.any():
            raise RuntimeError(f"the SAMSEG segmentation has no {name} voxels")
    ico_surf = _get_ico_surface(5)
    dirs = ico_surf['rr'] / np.linalg.norm(ico_surf['rr'], axis=1, keepdims=True)
    tris = ico_surf['tris']
    center = mne.transforms.apply_trans(vox2tkr, np.array(ndi.center_of_mass(inner)))
    radii = np.arange(0, SAMSEG_RMAX_MM, SAMSEG_STEP_MM)
    pts = center + dirs[:, None, :] * radii[None, :, None]
    vox = mne.transforms.apply_trans(np.linalg.inv(vox2tkr), pts.reshape(-1, 3)).T

    def outermost(m):
        inside = ndi.map_coordinates(m.astype(np.uint8), vox, order=0,
                                     mode='constant').reshape(len(dirs), len(radii)) > 0
        if not inside.any(1).all():
            raise RuntimeError("a ray from the head centre found no tissue")
        return radii[len(radii) - 1 - np.argmax(inside[:, ::-1], axis=1)]

    neighbours = [set() for _ in dirs]
    for a, b, c in tris:
        neighbours[a].update((b, c)); neighbours[b].update((a, c)); neighbours[c].update((a, b))
    neighbours = [np.array(sorted(n)) for n in neighbours]

    def smooth(r, n=2):
        for _ in range(n):
            r = np.array([0.5 * r[i] + 0.5 * r[nb].mean() for i, nb in enumerate(neighbours)])
        return r

    r_in, r_out, r_skin = (smooth(outermost(m)) for m in (inner, outer, skin))
    held = {'outer_skull': int((r_out < r_in + SAMSEG_MIN_GAP_MM).sum())}
    r_out = np.maximum(r_out, r_in + SAMSEG_MIN_GAP_MM)
    held['outer_skin'] = int((r_skin < r_out + SAMSEG_MIN_GAP_MM).sum())
    r_skin = np.maximum(r_skin, r_out + SAMSEG_MIN_GAP_MM)
    qc = dict(held=held, n=len(dirs),
              skull_mm=np.percentile(r_out - r_in, [5, 50, 95]),
              scalp_mm=np.percentile(r_skin - r_out, [5, 50, 95]))
    surfs = {name: (center + dirs * r[:, None], tris)
             for name, r in (('inner_skull', r_in), ('outer_skull', r_out), ('outer_skin', r_skin))}
    return surfs, qc


if method == 'samseg':
    import subprocess
    orig = os.path.join(subjects_dir, subject, 'mri', 'orig.mgz')
    if not os.path.isfile(orig):
        exit_with_error(product_items, f"FATAL: method 'samseg' needs the FreeSurfer subject's "
                        f"mri/orig.mgz, which is missing ({orig}).")
    samseg_dir = os.path.join(bem_dir, 'samseg')
    os.makedirs(samseg_dir, exist_ok=True)
    threads = (os.environ.get('SLURM_CPUS_PER_TASK') or os.environ.get('PBS_NUM_PPN')
               or str(len(os.sched_getaffinity(0))))
    add_info_to_product(product_items, f"Running SAMSEG on mri/orig.mgz ({threads} threads)...", "info")
    try:
        subprocess.run(['run_samseg', '-i', orig, '-o', samseg_dir, '--threads', threads],
                       check=True)
    except Exception as e:
        exit_with_error(product_items, f"FATAL: SAMSEG failed: {e}. Use method 'watershed' "
                        "or a template head model for this subject.")
    try:
        surfs, qc = _samseg_surfaces(os.path.join(samseg_dir, 'seg.mgz'))
    except Exception as e:
        exit_with_error(product_items, f"FATAL: could not build BEM surfaces from the SAMSEG "
                        f"segmentation: {e}. Use method 'watershed' or a template head model.")
    for name, (rr, tris) in surfs.items():
        f = os.path.join(bem_dir, f'{name}.surf')
        if os.path.lexists(f):  # replace watershed copies or links, never write through a link
            os.remove(f)
        mne.write_surface(f, rr, tris, overwrite=True)
    add_info_to_product(
        product_items,
        "SAMSEG BEM surfaces written (ico-5, {n} vertices each). Skull thickness "
        "{s[1]:.1f} mm (5-95%: {s[0]:.1f}-{s[2]:.1f}), scalp thickness {c[1]:.1f} mm "
        "({c[0]:.1f}-{c[2]:.1f}).".format(n=qc['n'], s=qc['skull_mm'], c=qc['scalp_mm']),
        "info")
    for name, k in qc['held'].items():
        if k:
            add_info_to_product(
                product_items,
                f"SAMSEG: {k} of {qc['n']} {name.replace('_', ' ')} vertices were held "
                f"{SAMSEG_MIN_GAP_MM:g} mm outside the surface below (the segmented layer is "
                "thinner there).",
                "warning" if k > 0.25 * qc['n'] else "info")

# == NESTING FIX (optional) ==
# make_bem_model requires inner skull inside outer skull inside outer skin. The
# watershed surfaces often break this where the skull is thin (and near a face
# removed by defacing). With fix_intersections, vertices that lie outside the
# enclosing surface, or within NEST_MARGIN_MM of it, are pulled toward the
# centroid of their own surface in small steps until the surfaces are nested
# (tested against the enclosing surface downsampled to `ico`, as make_bem_model does).
# No vertex may move more than fix_max_shift_mm: beyond that the surfaces are too
# wrong to patch and the App stops with an error.
NEST_MARGIN_MM = 1.0
NEST_STEP_MM = 0.25


def _as_seen_by_bem(rr, tris):
    """The surface as make_bem_model uses it: downsampled to `ico` when ico is set."""
    if ico is None:
        return rr, tris
    from mne.bem import _ico_downsample  # the downsampling make_bem_model applies
    surf = _ico_downsample(dict(rr=rr.copy(), tris=tris.copy()), ico)
    return surf['rr'], surf['tris']


def _nest(rr, outer_rr, outer_tris, max_shift):
    """Return (moved rr, per-vertex shift in mm), or (None, shift) past max_shift."""
    from scipy.spatial import cKDTree
    from mne.surface import _get_solids  # the interior test make_bem_model applies
    # Test against the enclosing surface as make_bem_model will see it: a coarser
    # ico mesh cuts corners, so nesting in the full mesh is not enough.
    outer_rr, outer_tris = _as_seen_by_bem(outer_rr, outer_tris)
    tri_rr = outer_rr[outer_tris]
    tree = cKDTree(outer_rr)
    centre = rr.mean(0)
    rr = rr.copy()
    shift = np.zeros(len(rr))
    while True:
        inside = np.abs(_get_solids(tri_rr, rr) / (2 * np.pi) - 1.0) <= 1e-5
        bad = ~inside | (tree.query(rr)[0] < NEST_MARGIN_MM)
        if not bad.any():
            return rr, shift
        if (shift[bad] + NEST_STEP_MM > max_shift + 1e-9).any():
            return None, shift
        d = rr[bad] - centre
        rr[bad] -= NEST_STEP_MM * d / np.linalg.norm(d, axis=1, keepdims=True)
        shift[bad] += NEST_STEP_MM


if fix_intersections and n_layers == 3:
    surf_files = {n: os.path.join(bem_dir, f'{n}.surf')
                  for n in ('inner_skull', 'outer_skull', 'outer_skin')}
    surfs = {}
    for n, f in surf_files.items():
        rr, tris, vol_info = mne.read_surface(f, read_metadata=True)
        surfs[n] = [rr.astype(float), tris, vol_info]
    moved = {}
    # outer skull inside the skin first, then inner skull inside the (moved) outer skull
    for inner, outer in (('outer_skull', 'outer_skin'), ('inner_skull', 'outer_skull')):
        new_rr, shift = _nest(surfs[inner][0], surfs[outer][0], surfs[outer][1], fix_max_shift_mm)
        if new_rr is None:
            exit_with_error(
                product_items,
                f"FATAL: the {inner.replace('_', ' ')} surface crosses the "
                f"{outer.replace('_', ' ')} by more than fix_max_shift_mm = {fix_max_shift_mm:g} mm "
                f"({int((shift > 0).sum())} vertices would have to move further). The watershed "
                "surfaces are too far off to patch; inspect them, or use a template head model.")
        surfs[inner][0] = new_rr
        moved[inner] = shift
    for n, shift in moved.items():
        if (shift > 0).any():
            f = surf_files[n]
            if os.path.islink(f):  # keep the watershed output itself untouched
                os.remove(f)
            mne.write_surface(f, surfs[n][0], surfs[n][1], volume_info=surfs[n][2], overwrite=True)
            add_info_to_product(
                product_items,
                f"fix_intersections: moved {int((shift > 0).sum())} of {len(shift)} "
                f"{n.replace('_', ' ')} vertices inward (max {shift.max():.2f} mm) to nest it "
                f"at least {NEST_MARGIN_MM:g} mm inside the next surface.",
                "warning")
        else:
            add_info_to_product(product_items, f"fix_intersections: {n.replace('_', ' ')} "
                                "already nested, unchanged.", "info")

# == MAKE BEM MODEL ==
try:
    model = mne.make_bem_model(
        subject, ico=ico, conductivity=conductivity,
        subjects_dir=subjects_dir
    )
    n_triangles = sum(s['ntri'] for s in model)
    add_info_to_product(
        product_items,
        f"BEM model: {len(model)} surface(s), {n_triangles} triangles total",
        "info"
    )
except Exception as e:
    _hint = ("" if fix_intersections or 'inside surface' not in str(e) else
             " Setting fix_intersections to true nests the surfaces by moving the offending "
             "vertices inward (by at most fix_max_shift_mm).")
    add_info_to_product(product_items, f"FATAL: make_bem_model failed: {e}.{_hint}", "error")
    create_product_json(product_items)
    sys.exit(1)

# == MAKE BEM SOLUTION ==
try:
    bem_sol = mne.make_bem_solution(model)
    add_info_to_product(product_items, "BEM solution computed.", "info")
except Exception as e:
    add_info_to_product(product_items, f"FATAL: make_bem_solution failed: {e}", "error")
    create_product_json(product_items)
    sys.exit(1)

# == SAVE BEM SOLUTION ==
bem_path = os.path.join('out_dir', 'meg.fif')  # meg/fif datatype requires meg.fif
try:
    mne.write_bem_solution(bem_path, bem_sol, overwrite=True)
    # Spec requires the written file to load with its MNE reader before
    # success is reported, so a truncated or corrupt write fails here
    # rather than three apps downstream.
    mne.read_bem_solution(bem_path)
    add_info_to_product(product_items, f"Saved: {bem_path}", "info")
except Exception as e:
    add_info_to_product(product_items, f"FATAL: Could not save BEM solution: {e}", "error")
    create_product_json(product_items)
    sys.exit(1)

# == QC FIGURE FOR PRODUCT.JSON — middle slice from all 3 orientations, side-by-side ==
_brain_surfaces = "white"
if not os.path.isfile(os.path.join(subjects_dir, subject, 'surf', 'lh.white')):
    _brain_surfaces = None

slices = {}
for orientation in ('coronal', 'axial', 'sagittal'):
    try:
        fig = mne.viz.plot_bem(
            subject=subject, subjects_dir=subjects_dir,
            brain_surfaces=_brain_surfaces,
            orientation=orientation, show=False
        )
        # Render fig, crop out the middle subplot, keep as RGB array.
        axes = fig.axes
        mid_ax = axes[len(axes) // 2]
        fig.canvas.draw()
        buf = fig.canvas.buffer_rgba()
        full_img = np.asarray(buf)[..., :3]
        bbox = mid_ax.get_position()
        h, w = full_img.shape[:2]
        x0, x1 = int(bbox.x0 * w), int(bbox.x1 * w)
        y0, y1 = int((1 - bbox.y1) * h), int((1 - bbox.y0) * h)
        slices[orientation] = full_img[y0:y1, x0:x1]
        plt.close(fig)
    except Exception as e:
        add_info_to_product(product_items, f"Could not plot BEM ({orientation}): {e}", "warning")

if slices:
    n = len(slices)
    combined, axes = plt.subplots(1, n, figsize=(4 * n, 4))
    if n == 1:
        axes = [axes]
    for ax, (orientation, img) in zip(axes, slices.items()):
        ax.imshow(img)
        ax.set_title(orientation, fontsize=10)
        ax.axis('off')
    thumb_path = os.path.join('out_figs', 'bem_thumb.png')
    combined.savefig(thumb_path, dpi=100, bbox_inches='tight')
    plt.close(combined)
    add_image_to_product(product_items, 'BEM surfaces — middle slice', filepath=thumb_path)

# == SAVE REPORT — interactive slider via report.add_bem() ==
# add_bem generates a slider through all MRI slices with BEM contours.
# decim=4 → ~60 slices; width=512 is standard MRI resolution.
report = mne.Report(title='BEM Report')
try:
    report.add_bem(
        subject=subject, subjects_dir=subjects_dir,
        title='BEM surfaces (interactive)',
        decim=4, width=512
    )
except Exception as e:
    add_info_to_product(product_items, f"Could not add interactive BEM to report: {e}", "warning")
    if os.path.isfile(os.path.join('out_figs', 'bem_thumb.png')):
        report.add_image(os.path.join('out_figs', 'bem_thumb.png'), title='BEM surfaces')
# Static slice series per orientation (BEM contours + white surface), as in the
# MNE forward-modelling tutorial, so every slice can be checked without the slider.
for orientation in ('coronal', 'axial', 'sagittal'):
    try:
        fig = mne.viz.plot_bem(subject=subject, subjects_dir=subjects_dir,
                               brain_surfaces=_brain_surfaces,
                               orientation=orientation, show=False)
        report.add_figure(fig, title=f'BEM surfaces on MRI ({orientation})', image_format='png')
        plt.close(fig)
    except Exception as e:
        add_info_to_product(product_items,
                            f"Could not add BEM figure ({orientation}) to report: {e}", "warning")
# A failed report must not cost us product.json: the real output is
# already on disk by this point, and an unguarded failure here would
# exit with a bare traceback and no diagnostics at all.
try:
    report.save(os.path.join('out_report', 'report.html'), overwrite=True, open_browser=False)
except Exception as e:
    add_info_to_product(product_items, f"Could not save HTML report: {e}", "warning")

add_info_to_product(product_items, "BEM computation completed successfully.", "success")
create_product_json(product_items)
print("Done.")
