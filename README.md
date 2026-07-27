# 3D Peripheral Nerve Segmentation with an MRF

This repository presents my contribution to an academic group project on
peripheral nerve segmentation. My work focused on a two-label, three-dimensional
Markov Random Field (MRF) method for segmenting myelin in X-ray phase-contrast
zoom tomography data.

The repository is intentionally small. The complete implementation is kept in
one Python file so that the original academic workflow remains easy to inspect.

> This is an academic image-analysis project, not a clinically validated system.

![MRF segmentation stages](assets/results/segmentation_steps.png)

## Research motivation

Peripheral nerves connect the central nervous system to the rest of the body.
The group project explored volumetric image-analysis methods for extracting
myelinated axons from a tomography scan of a wrist biopsy sample. The supplied
poster describes both MRF segmentation and deformable models; this repository
documents and implements only my MRF contribution.

## MRF pipeline

The script performs the following steps:

1. Load a multi-page TIFF volume and convert it to 32-bit floating point.
2. Min-max normalize voxel intensities to the range from 0 to 1.
3. Apply global Otsu thresholding to estimate the darker myelin mean and the
   brighter background mean.
4. Initialize the full label volume using an Otsu threshold calculated from the
   middle slice.
5. Run three synchronous MRF label-update iterations.
6. On the middle slice, remove myelin components smaller than 200 pixels, fill
   holes, derive an axon mask, and calculate pixel-based measurements.
7. Save the 3D labels as NIfTI and save two diagnostic figures.

Label `0` represents myelin and label `1` represents background. The unary term
is the squared distance between a normalized voxel intensity and each estimated
class mean. The pairwise term uses six axis-aligned neighbors. Its disagreement
penalty is `0.05` within each slice and `0.5` between slices, matching the
original implementation.

Each iteration selects the label with lower combined unary and pairwise energy.
This is a synchronous local update rather than a call to an external graph-cut
or probabilistic inference library. See [the methodology](docs/methodology.md)
for the implementation-level definition.

## Confirmed result artifacts

The included figures are preserved outputs from the original project. They were
not regenerated during this repository cleanup.

- [Segmentation stages](assets/results/segmentation_steps.png) compare the
  middle input slice, raw MRF labels, and cleaned myelin mask.
- [Intensity histogram](assets/results/intensity_histogram.png) shows the
  normalized voxel distribution and the estimated class means from the original
  run.
- [Academic poster](assets/poster.pdf) presents the wider group project. Its
  deformable-model sections describe another group contribution and are not
  implemented in this repository.

The poster reports MRF measurements for the project dataset. These are preserved
academic results, not newly reproduced benchmarks.

![Intensity histogram](assets/results/intensity_histogram.png)

## Installation

Python 3.10 or newer is recommended. Create an isolated environment and install
the libraries imported by the script:

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS or Linux
source .venv/bin/activate

python -m pip install -r requirements.txt
```

The original environment did not include reliable package-version records, so
the requirements are intentionally not pinned.

## Usage

```bash
python src/mrf_segmentation.py path/to/volume.tiff --output-dir outputs --no-show
```

Use `python src/mrf_segmentation.py --help` to see all options. The default
number of MRF iterations is three. Without `--no-show`, Matplotlib also opens
the saved figures interactively.

The command writes:

```text
outputs/
├── intensity_histogram.png
├── mrf_segmentation_output.nii.gz
└── segmentation_steps.png
```

The NIfTI output uses an identity affine because physical spacing and
orientation metadata are not available in the source script. Some commands may
require adaptation to the original data layout or local image metadata.

## Dataset preparation utilities

Small command-line helpers for checking, cleaning, converting, and consistently
renaming image datasets are documented in the
[image checker README](tools/image_checker/README.md). These utilities are
separate from the MRF segmentation pipeline, and no image dataset is included.

## Repository structure

```text
.
├── assets/
│   ├── poster.pdf
│   └── results/
│       ├── intensity_histogram.png
│       └── segmentation_steps.png
├── docs/
│   └── methodology.md
├── src/
│   └── mrf_segmentation.py
├── tools/
│   └── image_checker/
│       ├── README.md
│       ├── clean_dataset.py
│       ├── convert_and_rename_images.py
│       └── dataset_checker.py
├── .gitignore
├── README.md
└── requirements.txt
```

## Data availability and limitations

- The original tomography dataset is not included.
- Raw TIFF stacks, generated volume arrays, and NIfTI outputs are excluded from
  version control.
- End-to-end reproduction of the segmentation was not performed during this
  cleanup because the original publishable dataset and its acquisition metadata
  are unavailable.
- The implementation assumes a three-dimensional TIFF whose first axis is the
  slice axis.
- Min-max normalization requires non-constant input.
- `numpy.roll` gives the neighborhood calculation periodic behavior at volume
  boundaries, as in the original script.
- Post-processing and reported measurements are calculated only on the middle
  slice. Areas, radii, and thicknesses are in pixels, not physical units.
- No ground-truth labels, accuracy metrics, clinical evaluation, or full
  reproducibility claim is provided.

Only the included code and artifacts are documented as confirmed results.

## Academic attribution

This work was completed in 2026 for the DTU course **02506 Advanced Image
Analysis** as part of Group 19. The poster credits Burak Yenidzhe and Linnea Juul. My
repository contribution is the MRF segmentation implementation; the poster's
deformable-model work should not be attributed to this codebase.

Course reference from the supplied poster:

> Anders Bjorholm Dahl and Vedrana Andersen Dahl. *Advanced Image Analysis*.
> DTU Compute.
