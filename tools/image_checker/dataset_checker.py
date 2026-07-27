"""Inspect an image dataset and write quality and duplicate reports."""

from __future__ import annotations

import argparse
import csv
import hashlib
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageOps


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}
CorruptedFile = tuple[Path, str]
SmallImage = tuple[Path, int, int]
NonRgbImage = tuple[Path, str]
DuplicateGroups = list[list[Path]]


def file_sha256(file_path: Path) -> str:
    """Return the SHA-256 digest of a file."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(8192), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def average_hash(image: Image.Image, hash_size: int = 8) -> str:
    """Return the original average luminance hash for an image."""
    grayscale_image = ImageOps.grayscale(image)
    resized_image = grayscale_image.resize((hash_size, hash_size))
    if hasattr(resized_image, "get_flattened_data"):
        pixels = list(resized_image.get_flattened_data())
    else:
        pixels = list(resized_image.getdata())
    average_pixel = sum(pixels) / len(pixels)
    bits = "".join("1" if pixel > average_pixel else "0" for pixel in pixels)
    return hex(int(bits, 2))[2:].zfill(hash_size * hash_size // 4)


def inspect_dataset(
    dataset_path: Path,
    min_width: int = 256,
    min_height: int = 256,
    report_path: Path = Path("dataset_report.md"),
    issues_path: Path = Path("dataset_issues.csv"),
) -> None:
    """Inspect all supported images below a folder and write two reports."""
    if not dataset_path.exists():
        raise FileNotFoundError(
            f"Dataset folder does not exist: {dataset_path}"
        )

    all_files = [path for path in dataset_path.rglob("*") if path.is_file()]
    image_files = [
        path
        for path in all_files
        if path.suffix.lower() in IMAGE_EXTENSIONS
    ]

    extension_counter: Counter[str] = Counter()
    mode_counter: Counter[str] = Counter()
    size_counter: Counter[tuple[int, int]] = Counter()
    widths: list[int] = []
    heights: list[int] = []
    corrupted_files: list[CorruptedFile] = []
    small_images: list[SmallImage] = []
    non_rgb_images: list[NonRgbImage] = []
    exact_hash_groups: defaultdict[str, list[Path]] = defaultdict(list)
    visual_hash_groups: defaultdict[str, list[Path]] = defaultdict(list)
    valid_image_count = 0

    for image_path in image_files:
        extension_counter[image_path.suffix.lower()] += 1
        try:
            with Image.open(image_path) as image:
                image.verify()

            with Image.open(image_path) as image:
                image.load()
                width, height = image.size
                mode = image.mode

                valid_image_count += 1
                widths.append(width)
                heights.append(height)
                mode_counter[mode] += 1
                size_counter[(width, height)] += 1

                if width < min_width or height < min_height:
                    small_images.append((image_path, width, height))
                if mode != "RGB":
                    non_rgb_images.append((image_path, mode))

                exact_hash_groups[file_sha256(image_path)].append(image_path)
                visual_hash_groups[average_hash(image)].append(image_path)
        except Exception as error:
            corrupted_files.append((image_path, str(error)))

    exact_duplicate_groups = [
        files for files in exact_hash_groups.values() if len(files) > 1
    ]
    possible_visual_duplicate_groups = [
        files for files in visual_hash_groups.values() if len(files) > 1
    ]

    write_issues_csv(
        issues_path=issues_path,
        corrupted_files=corrupted_files,
        small_images=small_images,
        non_rgb_images=non_rgb_images,
        exact_duplicate_groups=exact_duplicate_groups,
        possible_visual_duplicate_groups=possible_visual_duplicate_groups,
    )
    write_markdown_report(
        report_path=report_path,
        dataset_path=dataset_path,
        total_files=len(all_files),
        image_file_count=len(image_files),
        valid_image_count=valid_image_count,
        extension_counter=extension_counter,
        mode_counter=mode_counter,
        size_counter=size_counter,
        widths=widths,
        heights=heights,
        corrupted_files=corrupted_files,
        small_images=small_images,
        non_rgb_images=non_rgb_images,
        exact_duplicate_groups=exact_duplicate_groups,
        possible_visual_duplicate_groups=possible_visual_duplicate_groups,
        min_width=min_width,
        min_height=min_height,
    )

    print(f"Report saved to: {report_path}")
    print(f"Issues saved to: {issues_path}")


def write_issues_csv(
    issues_path: Path,
    corrupted_files: list[CorruptedFile],
    small_images: list[SmallImage],
    non_rgb_images: list[NonRgbImage],
    exact_duplicate_groups: DuplicateGroups,
    possible_visual_duplicate_groups: DuplicateGroups,
) -> None:
    """Write individual issues and duplicate-group memberships to CSV."""
    with issues_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["issue_type", "file_path", "details"])

        for image_path, error in corrupted_files:
            writer.writerow(["corrupted_file", str(image_path), error])
        for image_path, width, height in small_images:
            writer.writerow(
                ["small_image", str(image_path), f"{width}x{height}"]
            )
        for image_path, mode in non_rgb_images:
            writer.writerow(["non_rgb_image", str(image_path), mode])

        for group_index, group in enumerate(
            exact_duplicate_groups,
            start=1,
        ):
            for image_path in group:
                writer.writerow(
                    [
                        "exact_duplicate",
                        str(image_path),
                        f"group_{group_index}",
                    ]
                )

        for group_index, group in enumerate(
            possible_visual_duplicate_groups,
            start=1,
        ):
            for image_path in group:
                writer.writerow(
                    [
                        "possible_visual_duplicate",
                        str(image_path),
                        f"group_{group_index}",
                    ]
                )


def write_markdown_report(
    report_path: Path,
    dataset_path: Path,
    total_files: int,
    image_file_count: int,
    valid_image_count: int,
    extension_counter: Counter[str],
    mode_counter: Counter[str],
    size_counter: Counter[tuple[int, int]],
    widths: list[int],
    heights: list[int],
    corrupted_files: list[CorruptedFile],
    small_images: list[SmallImage],
    non_rgb_images: list[NonRgbImage],
    exact_duplicate_groups: DuplicateGroups,
    possible_visual_duplicate_groups: DuplicateGroups,
    min_width: int,
    min_height: int,
) -> None:
    """Write the human-readable dataset quality report."""
    lines = [
        "# Dataset Quality Report\n",
        f"Dataset path: `{dataset_path}`\n",
        "## Summary\n",
        f"- Total files: {total_files}",
        f"- Image files: {image_file_count}",
        f"- Valid images: {valid_image_count}",
        f"- Corrupted images: {len(corrupted_files)}",
        f"- Small images below {min_width}x{min_height}: {len(small_images)}",
        f"- Non-RGB images: {len(non_rgb_images)}",
        f"- Exact duplicate groups: {len(exact_duplicate_groups)}",
        (
            "- Possible visual duplicate groups: "
            f"{len(possible_visual_duplicate_groups)}\n"
        ),
        "## File Extensions\n",
    ]

    for extension, count in extension_counter.most_common():
        lines.append(f"- `{extension}`: {count}")

    lines.append("\n## Color Modes\n")
    for mode, count in mode_counter.most_common():
        lines.append(f"- `{mode}`: {count}")

    lines.append("\n## Resolution Statistics\n")
    if widths and heights:
        lines.extend(
            [
                f"- Minimum width: {min(widths)}",
                f"- Maximum width: {max(widths)}",
                f"- Median width: {statistics.median(widths)}",
                f"- Minimum height: {min(heights)}",
                f"- Maximum height: {max(heights)}",
                f"- Median height: {statistics.median(heights)}",
            ]
        )

    lines.append("\n## Most Common Resolutions\n")
    for (width, height), count in size_counter.most_common(20):
        lines.append(f"- {width}x{height}: {count}")

    lines.append("\n## Minimum Cleaning Recommendations\n")
    if corrupted_files:
        lines.append("- Remove corrupted images.")
    if small_images:
        lines.append(
            f"- Remove or replace images smaller than "
            f"{min_width}x{min_height}."
        )
    if non_rgb_images:
        lines.append("- Convert non-RGB images to RGB before training.")
    if exact_duplicate_groups:
        lines.append("- Remove exact duplicate files.")
    if possible_visual_duplicate_groups:
        lines.append("- Manually review possible visual duplicates.")
    if len(extension_counter) > 1:
        lines.append(
            "- Convert all images to a single format, preferably JPG or PNG."
        )
    if len(size_counter) > 1:
        lines.append("- Resize all images to the same training resolution.")

    issues_found = any(
        [
            corrupted_files,
            small_images,
            non_rgb_images,
            exact_duplicate_groups,
            possible_visual_duplicate_groups,
            len(extension_counter) > 1,
            len(size_counter) > 1,
        ]
    )
    if not issues_found:
        lines.append("- No major basic dataset issues found.")

    lines.extend(
        [
            "\n## Notes\n",
            "- Exact duplicates are detected using file hash.",
            (
                "- Possible visual duplicates are detected using a simple "
                "average image hash."
            ),
            (
                "- Visual duplicate detection is approximate and should be "
                "reviewed manually."
            ),
        ]
    )
    report_path.write_text("\n".join(lines), encoding="utf-8")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Inspect an image dataset folder."
    )
    parser.add_argument(
        "dataset_path",
        type=Path,
        help="Path to the dataset folder.",
    )
    parser.add_argument("--min-width", type=int, default=256)
    parser.add_argument("--min-height", type=int, default=256)
    parser.add_argument(
        "--report",
        type=Path,
        default=Path("dataset_report.md"),
    )
    parser.add_argument(
        "--issues",
        type=Path,
        default=Path("dataset_issues.csv"),
    )
    return parser.parse_args()


def main() -> None:
    """Run the dataset inspection command."""
    args = parse_args()
    inspect_dataset(
        dataset_path=args.dataset_path,
        min_width=args.min_width,
        min_height=args.min_height,
        report_path=args.report,
        issues_path=args.issues,
    )


if __name__ == "__main__":
    main()
