<h1 align="center">Compute BEM Conductor Model from FreeSurfer</h1>

<p align="center">
  Builds a BEM conductor model for MEG/EEG forward modelling from a FreeSurfer subject with MNE-Python, with surfaces from the watershed algorithm or from a SAMSEG skull segmentation, with QC figures and a report.
</p>

<p align="center">
  <a href="https://github.com/brainlife/abcd-spec"><img src="https://img.shields.io/badge/ABCD_Spec-v1.1-green.svg" alt="ABCD Spec v1.1"></a>
  <a href="https://doi.org/10.25663/brainlife.app.899"><img src="https://img.shields.io/badge/Brainlife-brainlife.app.899-blue.svg" alt="Run on brainlife.io"></a>
  <a href="license.txt"><img src="https://img.shields.io/badge/License-AGPL--3.0-lightgrey.svg" alt="License"></a>
</p>

## At a glance

<!-- brainlife-app:begin (generated from the App manifest; edit the manifest, not this block) -->

> **Builds a BEM conductor model for MEG/EEG forward modelling from a FreeSurfer subject with MNE-Python, with surfaces from the watershed algorithm or from a SAMSEG skull segmentation, with QC figures and a report.**

If the BEM surfaces needed for the chosen number of layers are not in the subject's `bem/` folder (`inner_skull.surf`, `outer_skull.surf` and `outer_skin.surf` for 3 layers; `inner_skull.surf` alone for 1 layer), runs `mne watershed_bem`; with `method` `samseg` it instead segments the head with FreeSurfer's SAMSEG and builds the three surfaces from the inner-skull, skull and scalp labels. It then calls `mne.make_bem_model` with 1 or 3 layers and the chosen `ico` subdivision and `mne.make_bem_solution`, and saves the solution together with a QC thumbnail (`mne.viz.plot_bem`) and an interactive HTML report (`mne.Report.add_bem`). Progress messages and the thumbnail are also written to `product.json`. Use 3 layers for EEG or combined MEG+EEG and 1 layer for MEG only. Needs a FreeSurfer license.

| | |
|---|---|
| **Inputs** | `neuro/freesurfer` |
| **Outputs** | `neuro/meg/fif` (tag `bem`) · `generic/image/png` · `report/html` |
| **Container** | `brainlifemeeg/mne-freesurfer:1.12.1-7.4.1` |
| **Resources** | 4 CPUs · 16 GB memory · 2 h walltime |
| **Requires** | `FS_LICENSE` (or `FREESURFER_LICENSE`) |
| **Run it** | [doi.org/10.25663/brainlife.app.899](https://doi.org/10.25663/brainlife.app.899) |

#### Inputs

| Input | Datatype | Required | Description |
|---|---|---|---|
| `freesurfer` | `neuro/freesurfer` | yes (or `output`) | FreeSurfer recon-all subject directory. If it is not an existing directory, `subjects_dir` and `subject` must both be set; otherwise the App stops with an error in `product.json`. |
| `output` | `neuro/freesurfer` | no | Fallback for `freesurfer`, used when `freesurfer` is blank (`output` is the file id of the registered input). |

#### Outputs

| Output | Datatype | Description |
|---|---|---|
| `out_dir` | `neuro/meg/fif` (tag `bem`) | BEM conductor model solution (`meg.fif`) for forward modelling. |
| `out_figs` | `generic/image/png` | QC thumbnail of the BEM surfaces on the coronal, axial and sagittal middle slices (`bem_thumb.png`). |
| `out_report` | `report/html` | HTML report with BEM contours over MRI slices: an interactive slider and static coronal, axial and sagittal slice series (`report.html`). |

<details>
<summary><b>Parameters</b> (7)</summary>

| Parameter | Type | Default | Description |
|---|---|---|---|
| `n_layers` | number (`1` or `3`) | `3` | `3` → conductivities (0.3, 0.006, 0.3) S/m, brain/skull/skin (for EEG or MEG+EEG); `1` → (0.3,) S/m, inner skull only (for MEG only). Blank → `3`. |
| `ico` | number | `None` | Icosahedron subdivision of the BEM surfaces (integer, e.g. `4` or `5`). Blank or absent → `None`: no subsampling is applied. |
| `method` | string (`watershed` or `samseg`) | `watershed` | How the BEM surfaces are made. `watershed`: use the surfaces in `bem/`, running `mne watershed_bem` if they are missing (its outer skull is derived from the skin, so it can lie only a few mm under it). `samseg`: always rebuild all three surfaces from a FreeSurfer SAMSEG segmentation of `mri/orig.mgz`, which labels the skull explicitly (adds about 10 min). |
| `fix_intersections` | boolean | `false` | 3 layers only. If true, vertices of the outer skull that lie outside the skin, or of the inner skull outside the outer skull (or less than 1 mm inside it), are pulled toward their surface's centre until the surfaces are nested; each change is reported as a warning. If false, crossing surfaces stop the App. |
| `fix_max_shift_mm` | number | `3` | With `fix_intersections`: the largest distance (mm, in (0, 10]) any vertex may be moved; surfaces that need more stop the App with an error. |
| `subjects_dir` | string | `None` | FreeSurfer `SUBJECTS_DIR`. Blank or absent → the parent directory of the `freesurfer` path. |
| `subject` | string | `None` | FreeSurfer subject name. Blank or absent → the basename of the `freesurfer` path. |

</details>

<!-- brainlife-app:end -->

## Running the App

### On brainlife.io

Open the App at [doi.org/10.25663/brainlife.app.899](https://doi.org/10.25663/brainlife.app.899), choose the `neuro/freesurfer` dataset from your project as the `freesurfer` input, set the parameters and press **Execute**. The BEM solution (`neuro/meg/fif`, tag `bem`) and the HTML report (`report/html`) are saved to your project. The QC thumbnail is written to `out_figs/` and shown through `product.json`; it is not a registered output.

### Locally

You need [Singularity/Apptainer](https://apptainer.org/) (the App runs in `brainlifemeeg/mne-freesurfer:1.12.1-7.4.1`) and a FreeSurfer license, given either as the path of the license file in `FS_LICENSE` or as its text in `FREESURFER_LICENSE`.

1. Clone this repository:

   ```bash
   git clone --recurse-submodules --branch v1.0 https://github.com/BrainlifeMEEG/make-bem.git
   cd make-bem
   ```

2. Create `config.json` with the path to the FreeSurfer subject directory and the parameters:

   ```json
   {
       "freesurfer": "/path/to/subjects_dir/sub-01",
       "n_layers": 3,
       "ico": 4
   }
   ```

3. Point the App at your FreeSurfer license and run it:

   ```bash
   export FS_LICENSE=/path/to/freesurfer_license_file
   ./main
   ```

## Configuration Parameters

| key | type | default | description |
|---|---|---|---|
| `n_layers` | number (`1` or `3`) | `3` | Number of BEM layers passed to `mne.make_bem_model()`: `3` uses conductivities `(0.3, 0.006, 0.3)` S/m (brain/skull/skin; EEG or combined MEG+EEG), `1` uses `(0.3,)` S/m (inner skull only; MEG only). Any other value stops the App with an error in `product.json`. Blank → `3`. |
| `ico` | number | `None` | Icosahedron subdivision order of the BEM surfaces (integer, e.g. `4` or `5`). Blank, absent, `"None"` or `"none"` → `None`: no subsampling is applied. A non-integer value stops the App with an error in `product.json`. |
| `method` | string | `watershed` | `watershed`: the surfaces already in `bem/` are used; if missing, `mne watershed_bem` makes them. The watershed outer skull is derived from the skin surface, so it often lies only a few mm under the skin regardless of the real skull. `samseg`: `run_samseg` segments `mri/orig.mgz` (into `bem/samseg/`), and three masks are built from its labels: inner skull = all head labels except skull (165), extra-cerebral soft tissue (258) and eye fluid (259); outer skull = inner skull + skull; skin = outer skull + 258 + 259 (each closed, reduced to its largest component and hole-filled). Each surface is an ico-5 sphere (10242 vertices) whose vertices are moved, along rays from the centre of the inner-skull mask, to the outermost voxel of the mask, then smoothed over neighbours; each surface is kept at least 2 mm outside the one it encloses. The surfaces replace any `bem/*.surf`. The median and 5-95% range of skull and scalp thickness are reported, and the number of vertices held at the 2 mm minimum (a warning when more than a quarter). A failed SAMSEG run stops the App. Any other value stops the App. |
| `fix_intersections` | boolean | `false` | 3 layers only. Watershed surfaces often cross where the skull is thin (or near a face removed by defacing), which `mne.make_bem_model` refuses. If true, before the model is built, outer-skull vertices outside the outer skin, then inner-skull vertices outside the outer skull, or within 1 mm of it, are moved toward their own surface's centroid in 0.25 mm steps, using the same interior test as `make_bem_model`, until the surfaces are nested. Moved surfaces are written to `bem/<name>.surf` (the watershed output in `bem/watershed/` is kept); the number of moved vertices and the largest shift are reported as warnings. If false (or blank), crossing surfaces stop the App with an error. A value other than true/false stops the App. |
| `fix_max_shift_mm` | number | `3` | Largest distance (mm) any vertex may be moved by `fix_intersections`; must be in (0, 10]. If the surfaces cannot be nested within it, the App stops with an error (they are too far off to patch). Blank → `3`. |
| `subjects_dir` | string | `None` | Optional override for the FreeSurfer `SUBJECTS_DIR`. Blank or absent → the parent directory of the `freesurfer` path. |
| `subject` | string | `None` | Optional override for the FreeSurfer subject name. Blank or absent → the basename of the `freesurfer` path. |

## Local Testing

```bash
# Update config.json with the path to your FreeSurfer subject directory, then run
# (outside the container this needs MNE-Python and FreeSurfer installed locally;
# FREESURFER_HOME defaults to /usr/local/freesurfer when it is not set):
python3 main.py
```

## Technical Details

- Requires a FreeSurfer license: the `main` script copies the file named by `FS_LICENSE` (or writes
  the text of `FREESURFER_LICENSE`) to `freesurfer_license.txt` in the working directory (private, git-ignored, removed when the job ends) and
  binds it into the container as `/opt/freesurfer/license.txt`. The repository's own `license.txt` is
  not touched.
- Container image: `docker://brainlifemeeg/mne-freesurfer:1.12.1-7.4.1`.
- With `method` `watershed`, the watershed BEM step is skipped automatically when the required
  surfaces already exist in the subject's FreeSurfer directory; otherwise `mne watershed_bem`
  writes them into `<subjects_dir>/<subject>/bem/`.
- With `method` `samseg`, `run_samseg` uses the CPUs given to the job (`SLURM_CPUS_PER_TASK`,
  else all available). The surfaces are built by casting rays from one centre, so a head shape
  that a ray crosses twice (not star-shaped) is simplified to its outermost boundary. On a
  defaced MRI the scalp and skull in front of the face follow the cut.
- The written `meg.fif` is read back with `mne.read_bem_solution` before the App reports success.

## Troubleshooting

- **Please set FREESURFER_LICENSE or FS_LICENSE in resource environment**: Configure a FreeSurfer license on the compute resource.
- **make_bem_model failed: Surface inner skull is not completely inside surface outer skull**: the watershed surfaces cross. Set `fix_intersections` to true to nest them by small vertex moves, or inspect and fix the surfaces by hand.
- **FATAL: No FreeSurfer directory found**: set `freesurfer` to the subject's FreeSurfer directory (or set both `subjects_dir` and `subject`).

## Citing

If you use this App, please cite it, the software it builds on and brainlife.io:

- Compute BEM Conductor Model from FreeSurfer. brainlife.io App. [doi:10.25663/brainlife.app.899](https://doi.org/10.25663/brainlife.app.899)
- Gramfort A, et al. MEG and EEG data analysis with MNE-Python. Front Neurosci 7(267):1-13 (2013). [doi:10.3389/fnins.2013.00267](https://doi.org/10.3389/fnins.2013.00267)
- Fischl. FreeSurfer. *NeuroImage* 62:774-781 (2012). [doi:10.1016/j.neuroimage.2012.01.021](https://doi.org/10.1016/j.neuroimage.2012.01.021)
- Hayashi S, Caron BA, Heinsfeld AS, et al. brainlife.io: a decentralized and open-source cloud platform to support neuroscience research. *Nature Methods* 21:809–813 (2024). [doi:10.1038/s41592-024-02237-2](https://doi.org/10.1038/s41592-024-02237-2)
- Avesani P, McPherson B, Hayashi S, et al. The open diffusion data derivatives, brain data upcycling via integrated publishing of derivatives and reproducible open cloud services. *Scientific Data* 6:69 (2019). [doi:10.1038/s41597-019-0073-y](https://doi.org/10.1038/s41597-019-0073-y)

## Authors

- Maximilien Chaumon (https://github.com/dnacombo)
- Anandapadmanabhan Unnikrishnan (https://github.com/obVdo)

## Funding

[![Wellcome-226486/Z/22/Z](https://img.shields.io/badge/Wellcome-226486%2FZ%2F22%2FZ-purple.svg)](https://wellcome.org/)
[![NIH-NINDS-U24NS140384](https://img.shields.io/badge/NIH_NINDS-U24NS140384-green.svg)](https://reporter.nih.gov/project-details/11261037)
[![NIH-NINDS-UM1NS132207](https://img.shields.io/badge/NIH_NINDS-UM1NS132207-green.svg)](https://reporter.nih.gov/project-details/11411328)
[![NIH-NIBIB-R01EB029272](https://img.shields.io/badge/NIH_NIBIB-R01EB029272-green.svg)](https://reporter.nih.gov/project-details/10262925)
[![NIH-NIBIB-R01EB030896](https://img.shields.io/badge/NIH_NIBIB-R01EB030896-green.svg)](https://reporter.nih.gov/project-details/10428625)
[![NIH-NIMH-R01MH126699](https://img.shields.io/badge/NIH_NIMH-R01MH126699-green.svg)](https://reporter.nih.gov/project-details/10460628)
[![NIH-NIDCD-R01DC020088](https://img.shields.io/badge/NIH_NIDCD-R01DC020088-green.svg)](https://reporter.nih.gov/project-details/11140284)
[![NSF-BCS-1734853](https://img.shields.io/badge/NSF_BCS-1734853-blue.svg)](https://www.nsf.gov/awardsearch/showAward?AWD_ID=1734853)
[![NSF-BCS-2203524](https://img.shields.io/badge/NSF_BCS-2203524-blue.svg)](https://www.nsf.gov/awardsearch/showAward?AWD_ID=2203524)
[![NSF-IIS-1636893](https://img.shields.io/badge/NSF_IIS-1636893-blue.svg)](https://www.nsf.gov/awardsearch/showAward?AWD_ID=1636893)
[![NSF-OAC-2148729](https://img.shields.io/badge/NSF_OAC-2148729-blue.svg)](https://www.nsf.gov/awardsearch/showAward?AWD_ID=2148729)
[![NSF-IIS-1912270](https://img.shields.io/badge/NSF_IIS-1912270-blue.svg)](https://www.nsf.gov/awardsearch/showAward?AWD_ID=1912270)
[![NSF-IIS-2148700](https://img.shields.io/badge/NSF_IIS-2148700-blue.svg)](https://www.nsf.gov/awardsearch/showAward?AWD_ID=2148700)
[![NSF-OAC-1916518](https://img.shields.io/badge/NSF_OAC-1916518-blue.svg)](https://www.nsf.gov/awardsearch/showAward?AWD_ID=1916518)
[![ANR-20-NEUC-0004](https://img.shields.io/badge/ANR-20--NEUC--0004-orange.svg)](https://anr.fr/Project-ANR-20-NEUC-0004/)

<sub>brainlife.io, which runs this App, is publicly funded by Wellcome, the U.S. National Institutes of Health and the U.S. National Science Foundation; acknowledging that support helps keep it running. These Apps were also supported by the French Agence Nationale de la Recherche (ANR-20-NEUC-0004).</sub>

## License

Copyright (c) 2026 MEEG Brainlife team. Licensed under AGPL-3.0, see [license.txt](license.txt).
