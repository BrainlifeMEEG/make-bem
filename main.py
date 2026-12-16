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
    print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
    create_product_json(product_items)
    sys.exit(1)

if not os.path.isdir(os.path.join(subjects_dir, subject)):
    add_info_to_product(
        product_items,
        f"FATAL: FreeSurfer subject directory not found: "
        f"{os.path.join(subjects_dir, subject)}",
        "error"
    )
    print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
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
    print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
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
        print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
        create_product_json(product_items)
        sys.exit(1)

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
    print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
    create_product_json(product_items)
    sys.exit(1)

add_info_to_product(
    product_items,
    f"BEM parameters: {n_layers}-layer | ico={ico} | conductivity={conductivity} S/m",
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

if surfaces_exist:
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
        print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
        create_product_json(product_items)
        sys.exit(1)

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
    add_info_to_product(product_items, f"FATAL: make_bem_model failed: {e}", "error")
    print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
    create_product_json(product_items)
    sys.exit(1)

# == MAKE BEM SOLUTION ==
try:
    bem_sol = mne.make_bem_solution(model)
    add_info_to_product(product_items, "BEM solution computed.", "info")
except Exception as e:
    add_info_to_product(product_items, f"FATAL: make_bem_solution failed: {e}", "error")
    print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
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
    print(f"ERROR: {product_items[-1]['msg']}", file=sys.stderr)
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
