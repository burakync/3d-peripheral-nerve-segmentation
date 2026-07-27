"""Select and move or delete image files using dataset-cleaning rules."""

from __future__ import annotations

import argparse
import csv
import shutil
from collections import defaultdict
from pathlib import Path

from PIL import Image


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}


def parse_size(size_text: str) -> tuple[int, int]:
    """Parse a WIDTHxHEIGHT argument."""
    normalized = size_text.lower().replace(" ", "")
    if "x" not in normalized:
        raise ValueError("Size must be written like 216x216")

    width_text, height_text = normalized.split("x", maxsplit=1)
    return int(width_text), int(height_text)


def find_image_files(dataset_folder: Path, recursive: bool) -> list[Path]:
    """Return supported images from the top level or all nested folders."""
    candidates = (
        dataset_folder.rglob("*")
        if recursive
        else dataset_folder.iterdir()
    )
    return [
        path
        for path in candidates
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    ]


def get_unique_target_path(
    target_folder: Path,
    source_path: Path,
) -> Path:
    """Return a non-conflicting destination for a moved file."""
    target_path = target_folder / source_path.name
    counter = 1

    while target_path.exists():
        target_path = (
            target_folder
            / f"{source_path.stem}_{counter}{source_path.suffix}"
        )
        counter += 1

    return target_path


def load_duplicate_groups(
    issues_csv: Path,
    include_exact_duplicates: bool,
    include_possible_duplicates: bool,
) -> dict[str, list[Path]]:
    """Load selected duplicate groups from a checker issues CSV."""
    duplicate_groups: defaultdict[str, list[Path]] = defaultdict(list)

    if not issues_csv.exists():
        raise FileNotFoundError(f"Issues CSV file not found: {issues_csv}")

    allowed_issue_types: set[str] = set()
    if include_exact_duplicates:
        allowed_issue_types.add("exact_duplicate")
    if include_possible_duplicates:
        allowed_issue_types.add("possible_visual_duplicate")

    with issues_csv.open("r", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            issue_type = row["issue_type"]
            if issue_type in allowed_issue_types:
                group_name = f"{issue_type}_{row['details']}"
                duplicate_groups[group_name].append(Path(row["file_path"]))

    return dict(duplicate_groups)


def collect_duplicate_files_to_clean(
    duplicate_groups: dict[str, list[Path]],
) -> list[Path]:
    """Keep the first existing file and select later files in each group."""
    files_to_clean: list[Path] = []

    for group_name, files in duplicate_groups.items():
        existing_files = [file for file in files if file.exists()]
        if len(existing_files) <= 1:
            continue

        file_to_keep = existing_files[0]
        duplicate_files = existing_files[1:]

        print(f"\n{group_name}")
        print(f"Keeping: {file_to_keep}")
        for file_path in duplicate_files:
            print(f"Selected duplicate: {file_path}")
            files_to_clean.append(file_path)

    return files_to_clean


def collect_images_by_exact_size(
    dataset_folder: Path,
    exact_size: tuple[int, int],
    recursive: bool,
) -> list[Path]:
    """Select readable images whose dimensions equal the requested size."""
    target_width, target_height = exact_size
    selected_files: list[Path] = []

    for image_path in find_image_files(dataset_folder, recursive):
        try:
            with Image.open(image_path) as image:
                width, height = image.size
            if width == target_width and height == target_height:
                selected_files.append(image_path)
        except Exception as error:
            print(f"Could not read image: {image_path} | {error}")

    return selected_files


def collect_images_smaller_than(
    dataset_folder: Path,
    minimum_size: tuple[int, int],
    recursive: bool,
) -> list[Path]:
    """Select readable images smaller than either requested dimension."""
    minimum_width, minimum_height = minimum_size
    selected_files: list[Path] = []

    for image_path in find_image_files(dataset_folder, recursive):
        try:
            with Image.open(image_path) as image:
                width, height = image.size
            if width < minimum_width or height < minimum_height:
                selected_files.append(image_path)
        except Exception as error:
            print(f"Could not read image: {image_path} | {error}")

    return selected_files


def clean_files(
    files_to_clean: list[Path],
    backup_folder: Path,
    action: str,
    dry_run: bool,
) -> None:
    """Move or delete unique existing files, or print a dry run."""
    unique_files: list[Path] = []
    seen_files: set[Path] = set()

    for file_path in files_to_clean:
        resolved_path = file_path.resolve()
        if resolved_path not in seen_files and file_path.exists():
            unique_files.append(file_path)
            seen_files.add(resolved_path)

    if not unique_files:
        print("\nNo files selected for cleaning.")
        return

    if action == "move":
        backup_folder.mkdir(parents=True, exist_ok=True)

    print("\nSelected files:")
    for file_path in unique_files:
        if action == "move":
            target_path = get_unique_target_path(backup_folder, file_path)
            print(f"Move: {file_path} -> {target_path}")
        elif action == "delete":
            print(f"Delete: {file_path}")

    if dry_run:
        print(
            f"\nDry run complete. {len(unique_files)} files would be processed."
        )
        return

    for file_path in unique_files:
        if action == "move":
            target_path = get_unique_target_path(backup_folder, file_path)
            shutil.move(str(file_path), str(target_path))
        elif action == "delete":
            file_path.unlink()

    print(f"\nDone. Processed files: {len(unique_files)}")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Clean image datasets using selected rules."
    )
    parser.add_argument("dataset_folder", type=Path)
    parser.add_argument(
        "--issues",
        type=Path,
        default=Path("dataset_issues.csv"),
    )
    parser.add_argument(
        "--backup-folder",
        type=Path,
        default=Path("removed_images"),
    )
    parser.add_argument("--exact-duplicates", action="store_true")
    parser.add_argument("--possible-duplicates", action="store_true")
    parser.add_argument("--exact-size")
    parser.add_argument("--smaller-than")
    parser.add_argument("--recursive", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--action",
        choices=["move", "delete"],
        default="move",
    )
    return parser.parse_args()


def main() -> None:
    """Run the dataset-cleaning command."""
    args = parse_args()
    if not args.dataset_folder.exists():
        raise FileNotFoundError(
            f"Dataset folder not found: {args.dataset_folder}"
        )

    files_to_clean: list[Path] = []

    if args.exact_duplicates or args.possible_duplicates:
        duplicate_groups = load_duplicate_groups(
            issues_csv=args.issues,
            include_exact_duplicates=args.exact_duplicates,
            include_possible_duplicates=args.possible_duplicates,
        )
        files_to_clean.extend(
            collect_duplicate_files_to_clean(duplicate_groups)
        )

    if args.exact_size:
        exact_size = parse_size(args.exact_size)
        exact_size_files = collect_images_by_exact_size(
            dataset_folder=args.dataset_folder,
            exact_size=exact_size,
            recursive=args.recursive,
        )
        print(
            f"\nImages with exact size {args.exact_size}: "
            f"{len(exact_size_files)}"
        )
        files_to_clean.extend(exact_size_files)

    if args.smaller_than:
        minimum_size = parse_size(args.smaller_than)
        small_files = collect_images_smaller_than(
            dataset_folder=args.dataset_folder,
            minimum_size=minimum_size,
            recursive=args.recursive,
        )
        print(
            f"\nImages smaller than {args.smaller_than}: "
            f"{len(small_files)}"
        )
        files_to_clean.extend(small_files)

    clean_files(
        files_to_clean=files_to_clean,
        backup_folder=args.backup_folder,
        action=args.action,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
