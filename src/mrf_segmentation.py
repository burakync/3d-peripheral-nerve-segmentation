"""Segment a 3D peripheral-nerve tomography volume with a two-label MRF."""

from __future__ import annotations

import argparse
import inspect
from pathlib import Path
from typing import NamedTuple

import matplotlib.pyplot as plt
import nibabel as nib
import numpy as np
from scipy import ndimage as ndi
from skimage import filters, io, measure, morphology


DEFAULT_ITERATIONS = 3
DEFAULT_BETA_XY = 0.05
DEFAULT_BETA_Z = 0.5
DEFAULT_MIN_OBJECT_SIZE = 200

# The original implementation uses six axis-aligned neighbors. np.roll preserves
# its periodic boundary behavior at the volume edges.
NEIGHBOR_OFFSETS = (
    (0, 1, 0, DEFAULT_BETA_XY),
    (0, -1, 0, DEFAULT_BETA_XY),
    (0, 0, 1, DEFAULT_BETA_XY),
    (0, 0, -1, DEFAULT_BETA_XY),
    (1, 0, 0, DEFAULT_BETA_Z),
    (-1, 0, 0, DEFAULT_BETA_Z),
)


class SegmentationSummary(NamedTuple):
    """Pixel-based measurements calculated from the processed middle slice."""

    nerve_count: int
    myelin_density: float
    average_nerve_area: float
    average_axon_area: float
    average_myelin_area: float
    average_nerve_radius: float
    average_axon_radius: float
    average_myelin_thickness: float


def load_and_normalize_volume(input_path: Path) -> np.ndarray:
    """Load a TIFF volume and min-max normalize its intensities to [0, 1]."""
    volume = io.imread(input_path).astype(np.float32)
    intensity_range = float(np.max(volume) - np.min(volume))
    if intensity_range == 0:
        raise ValueError("The input volume has no intensity variation.")
    return (volume - np.min(volume)) / intensity_range


def estimate_class_means(volume: np.ndarray) -> tuple[float, float]:
    """Estimate darker myelin and brighter background means with global Otsu."""
    global_threshold = filters.threshold_otsu(volume)
    myelin_mean = float(np.mean(volume[volume < global_threshold]))
    background_mean = float(np.mean(volume[volume >= global_threshold]))
    return myelin_mean, background_mean


def initialize_labels(volume: np.ndarray, middle_slice: np.ndarray) -> np.ndarray:
    """Initialize the full volume using an Otsu threshold from its middle slice."""
    initial_threshold = filters.threshold_otsu(middle_slice)
    return (volume > initial_threshold).astype(np.int8)


def calculate_unary_costs(
    volume: np.ndarray,
    myelin_mean: float,
    background_mean: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Return squared-distance costs for myelin (0) and background (1)."""
    myelin_cost = (volume - myelin_mean) ** 2
    background_cost = (volume - background_mean) ** 2
    return myelin_cost, background_cost


def run_mrf_inference(
    volume: np.ndarray,
    labels: np.ndarray,
    myelin_mean: float,
    background_mean: float,
    iterations: int,
) -> np.ndarray:
    """Run the original synchronous two-label six-neighbor MRF updates."""
    unary_myelin, unary_background = calculate_unary_costs(
        volume, myelin_mean, background_mean
    )

    for iteration in range(iterations):
        myelin_energy = unary_myelin.copy()
        background_energy = unary_background.copy()

        for dz, dy, dx, weight in NEIGHBOR_OFFSETS:
            shifted_labels = np.roll(
                labels,
                shift=(dz, dy, dx),
                axis=(0, 1, 2),
            )
            myelin_energy += weight * (shifted_labels != 0)
            background_energy += weight * (shifted_labels != 1)

        labels = (background_energy < myelin_energy).astype(np.int8)
        print(f"Iteration {iteration + 1} completed.")

    return labels


def postprocess_middle_slice(
    labels: np.ndarray,
    middle_index: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Remove small myelin regions and derive filled-nerve and axon masks."""
    myelin_mask = labels[middle_index] == 0
    remove_parameters = inspect.signature(
        morphology.remove_small_objects
    ).parameters
    if "max_size" in remove_parameters:
        # scikit-image >= 0.26 removes objects <= max_size. Using 199 is
        # equivalent to the original min_size=200 behavior.
        cleaned_myelin = morphology.remove_small_objects(
            myelin_mask,
            max_size=DEFAULT_MIN_OBJECT_SIZE - 1,
        )
    else:
        cleaned_myelin = morphology.remove_small_objects(
            myelin_mask,
            min_size=DEFAULT_MIN_OBJECT_SIZE,
        )
    filled_nerves = ndi.binary_fill_holes(cleaned_myelin)
    axon_mask = filled_nerves ^ cleaned_myelin
    return cleaned_myelin, filled_nerves, axon_mask


def calculate_middle_slice_measurements(
    cleaned_myelin: np.ndarray,
    filled_nerves: np.ndarray,
    axon_mask: np.ndarray,
) -> SegmentationSummary:
    """Calculate the same area and equivalent-radius measurements as the source."""
    labeled_nerves = measure.label(filled_nerves)
    nerve_count = int(np.max(labeled_nerves))
    myelin_density = float(np.sum(cleaned_myelin) / cleaned_myelin.size * 100)

    nerve_areas: list[float] = []
    axon_areas: list[float] = []
    myelin_areas: list[float] = []
    nerve_radii: list[float] = []
    axon_radii: list[float] = []
    myelin_thicknesses: list[float] = []

    for region in measure.regionprops(labeled_nerves):
        min_row, min_col, max_row, max_col = region.bbox
        nerve_crop = (
            labeled_nerves[min_row:max_row, min_col:max_col] == region.label
        )
        axon_crop = (
            axon_mask[min_row:max_row, min_col:max_col] & nerve_crop
        )
        myelin_crop = (
            cleaned_myelin[min_row:max_row, min_col:max_col] & nerve_crop
        )

        nerve_area = float(region.area)
        axon_area = float(np.sum(axon_crop))
        myelin_area = float(np.sum(myelin_crop))

        if axon_area > 0:
            nerve_radius = float(np.sqrt(nerve_area / np.pi))
            axon_radius = float(np.sqrt(axon_area / np.pi))

            nerve_areas.append(nerve_area)
            axon_areas.append(axon_area)
            myelin_areas.append(myelin_area)
            nerve_radii.append(nerve_radius)
            axon_radii.append(axon_radius)
            myelin_thicknesses.append(nerve_radius - axon_radius)

    def average(values: list[float]) -> float:
        return float(np.mean(values)) if values else 0.0

    return SegmentationSummary(
        nerve_count=nerve_count,
        myelin_density=myelin_density,
        average_nerve_area=average(nerve_areas),
        average_axon_area=average(axon_areas),
        average_myelin_area=average(myelin_areas),
        average_nerve_radius=average(nerve_radii),
        average_axon_radius=average(axon_radii),
        average_myelin_thickness=average(myelin_thicknesses),
    )


def print_summary(summary: SegmentationSummary) -> None:
    """Print middle-slice measurements in the original report format."""
    print("\n" + "=" * 50)
    print("MICROSTRUCTURAL MEASUREMENTS")
    print(f"Total Nerve Count: {summary.nerve_count}")
    print(f"Global Myelin Density: {summary.myelin_density:.2f}%\n")
    print("AREA METRICS (pixels):")
    print(f"  - Average Nerve Area: {summary.average_nerve_area:.2f}")
    print(f"      * Average Axon Area: {summary.average_axon_area:.2f}")
    print(f"      * Average Myelin Area: {summary.average_myelin_area:.2f}\n")
    print("RADIUS & THICKNESS METRICS (pixels):")
    print(f"  - Average Nerve Radius: {summary.average_nerve_radius:.2f}")
    print(f"      * Average Axon Radius: {summary.average_axon_radius:.2f}")
    print(
        "      * Average Myelin Thickness: "
        f"{summary.average_myelin_thickness:.2f}"
    )
    print("=" * 50)


def save_nifti(labels: np.ndarray, output_path: Path) -> None:
    """Save the transposed binary label volume as an identity-affine NIfTI."""
    output_volume = labels.astype(np.uint8) * 255
    transposed_volume = np.transpose(output_volume, (2, 1, 0))
    image = nib.Nifti1Image(transposed_volume, affine=np.eye(4))
    nib.save(image, output_path)
    print(f"3D volume saved as '{output_path}' for ParaView.")


def save_visualizations(
    volume: np.ndarray,
    labels: np.ndarray,
    cleaned_myelin: np.ndarray,
    middle_index: int,
    myelin_mean: float,
    background_mean: float,
    steps_path: Path,
    histogram_path: Path,
    show_plots: bool,
) -> None:
    """Save the original pipeline comparison and intensity histogram figures."""
    figure, axes = plt.subplots(1, 3, figsize=(18, 6))
    axes[0].imshow(volume[middle_index], cmap="gray")
    axes[0].set_title("Original Slice")
    axes[1].imshow(labels[middle_index], cmap="jet")
    axes[1].set_title("Raw MRF Result")
    axes[2].imshow(cleaned_myelin, cmap="gray")
    axes[2].set_title("Cleaned Myelin Mask")
    figure.tight_layout()
    figure.savefig(steps_path)

    histogram = plt.figure(figsize=(10, 6))
    plt.hist(
        volume.flatten(),
        bins=256,
        range=(0, 1),
        color="gray",
        alpha=0.6,
        label="Pixel Distribution",
    )
    plt.axvline(
        x=myelin_mean,
        color="blue",
        linestyle="--",
        label=rf"$\mu_m$ (Myelin) = {myelin_mean:.2f}",
    )
    plt.axvline(
        x=background_mean,
        color="red",
        linestyle="--",
        label=rf"$\mu_b$ (Background) = {background_mean:.2f}",
    )
    plt.title("Voxel Intensity Distribution", fontsize=14)
    plt.xlabel("Normalized Pixel Value", fontsize=12)
    plt.ylabel("Frequency", fontsize=12)
    plt.legend()
    plt.grid(axis="y", alpha=0.3)
    histogram.tight_layout()
    histogram.savefig(histogram_path, dpi=300)

    if show_plots:
        plt.show()
    else:
        plt.close("all")


def run_nerve_segmentation_pipeline(
    input_path: Path,
    output_directory: Path,
    iterations: int = DEFAULT_ITERATIONS,
    show_plots: bool = True,
) -> None:
    """Run loading, MRF inference, middle-slice analysis, and output saving."""
    output_directory.mkdir(parents=True, exist_ok=True)
    volume = load_and_normalize_volume(input_path)
    middle_index = volume.shape[0] // 2

    myelin_mean, background_mean = estimate_class_means(volume)
    print(
        "Calculated Means -> "
        f"Myelin (mu_m): {myelin_mean:.4f}, "
        f"Background (mu_b): {background_mean:.4f}"
    )

    labels = initialize_labels(volume, volume[middle_index])
    labels = run_mrf_inference(
        volume,
        labels,
        myelin_mean,
        background_mean,
        iterations,
    )
    cleaned_myelin, filled_nerves, axon_mask = postprocess_middle_slice(
        labels,
        middle_index,
    )
    summary = calculate_middle_slice_measurements(
        cleaned_myelin,
        filled_nerves,
        axon_mask,
    )
    print_summary(summary)

    save_nifti(labels, output_directory / "mrf_segmentation_output.nii.gz")
    save_visualizations(
        volume=volume,
        labels=labels,
        cleaned_myelin=cleaned_myelin,
        middle_index=middle_index,
        myelin_mean=myelin_mean,
        background_mean=background_mean,
        steps_path=output_directory / "segmentation_steps.png",
        histogram_path=output_directory / "intensity_histogram.png",
        show_plots=show_plots,
    )


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Segment a 3D TIFF volume with the project's two-label Markov "
            "Random Field pipeline."
        )
    )
    parser.add_argument("input", type=Path, help="Path to the input TIFF volume.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("outputs"),
        help="Directory for the NIfTI volume and PNG figures (default: outputs).",
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=DEFAULT_ITERATIONS,
        help=f"Number of MRF update iterations (default: {DEFAULT_ITERATIONS}).",
    )
    parser.add_argument(
        "--no-show",
        action="store_true",
        help="Save figures without opening interactive plot windows.",
    )
    return parser.parse_args()


def main() -> None:
    """Run the command-line interface."""
    args = parse_args()
    if args.iterations < 0:
        raise ValueError("--iterations must be zero or greater.")
    run_nerve_segmentation_pipeline(
        input_path=args.input,
        output_directory=args.output_dir,
        iterations=args.iterations,
        show_plots=not args.no_show,
    )


if __name__ == "__main__":
    main()
