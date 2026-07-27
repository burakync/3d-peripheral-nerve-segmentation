# MRF methodology

This document explains only the Markov Random Field implementation in
`src/mrf_segmentation.py`. The supplied group poster also discusses deformable
models, but that method is not present in this repository.

## Input representation and preprocessing

The input is read as a multi-page TIFF and treated as a three-dimensional NumPy
array with axes `(slice, row, column)`. The code converts it to `float32` and
applies volume-wide min-max normalization:

```text
normalized = (volume - volume minimum) / (volume maximum - volume minimum)
```

The implementation requires intensity variation and does not use voxel spacing,
orientation, or acquisition metadata.

## Labels and initialization

The model has two labels:

- `0`: darker myelin
- `1`: brighter background

A global Otsu threshold separates the normalized volume into darker and brighter
sets. Their means become the myelin mean and background mean. A second Otsu
threshold, calculated from the middle slice, initializes every slice of the
label volume according to voxel intensity.

## Unary energy

For normalized voxel intensity `v`, the two data costs are implemented as:

```text
myelin cost    = (v - myelin mean)^2
background cost = (v - background mean)^2
```

The means are estimated once before inference and remain fixed during all
iterations.

## Pairwise energy and neighborhood

Each voxel uses the six axis-aligned neighbors at offsets:

```text
(0, +1, 0), (0, -1, 0), (0, 0, +1), (0, 0, -1),
(+1, 0, 0), (-1, 0, 0)
```

A candidate label receives a penalty when it differs from a neighbor's current
label. The original anisotropic weights are preserved:

- `beta_xy = 0.05` for the four neighbors within a slice;
- `beta_z = 0.5` for the two neighbors between slices.

Neighbors are produced with `numpy.roll`. This gives the calculation periodic
boundary behavior: an edge voxel can use a label from the opposite edge. This
is an implementation detail of the supplied source, not a new modeling choice.

## Inference

The script performs three iterations by default. During one iteration, it:

1. copies the two unary-cost volumes;
2. adds disagreement penalties for all six shifted label volumes;
3. assigns background where its total energy is strictly lower than the myelin
   energy, and assigns myelin otherwise.

All voxels are updated together after their energies have been calculated from
the preceding label volume. The code therefore implements a synchronous local
energy update. No graph-cut, belief-propagation, or dedicated MRF optimizer is
called, so the implementation does not establish a global energy minimum.

## Middle-slice post-processing

Post-processing is two-dimensional and applies only to the middle slice:

1. select voxels labeled as myelin;
2. remove connected myelin components smaller than 200 pixels;
3. fill holes inside the remaining myelin mask to form filled nerve regions;
4. define axon pixels as the filled regions that are not myelin;
5. label connected filled regions.

For regions that contain at least one axon pixel, the script reports average
areas and equivalent-circle radii. Myelin thickness is the equivalent nerve
radius minus the equivalent axon radius. These values are image-derived pixel
measurements, not calibrated physical measurements.

## Outputs and interpretation

The full MRF label volume is multiplied by 255, transposed from
`(slice, row, column)` to `(column, row, slice)`, and saved as NIfTI with an
identity affine. The file is suitable for visual inspection, but the identity
affine does not encode original physical coordinates.

Two PNG figures are also saved:

- the middle input slice, raw middle-slice labels, and cleaned myelin mask;
- the full normalized intensity histogram with the two estimated class means.

The included PNG files and poster are preserved artifacts from the original
academic project. The original tomography data is not published here, so the
reported result and measurements were not reproduced during repository cleanup.
