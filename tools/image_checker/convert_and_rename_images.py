"""Convert image files to a common format and assign sequential names."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}
FORMAT_MAP = {
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "png": "PNG",
    "webp": "WEBP",
}


def find_image_files(input_folder: Path, recursive: bool) -> list[Path]:
    """Return sorted supported image files from the requested folder depth."""
    candidates = input_folder.rglob("*") if recursive else input_folder.iterdir()
    return sorted(
        path
        for path in candidates
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def prepare_image_for_format(
    image: Image.Image,
    output_format: str,
) -> Image.Image:
    """Convert image mode for the requested Pillow output format."""
    normalized_format = output_format.upper()

    if normalized_format in {"JPEG", "JPG"}:
        if image.mode in {"RGBA", "LA", "P"}:
            background = Image.new("RGB", image.size, (255, 255, 255))
            if image.mode == "P":
                image = image.convert("RGBA")
            mask = image.split()[-1] if image.mode in {"RGBA", "LA"} else None
            background.paste(image, mask=mask)
            return background
        return image.convert("RGB")

    if normalized_format == "PNG":
        if image.mode in {"RGBA", "LA", "P"}:
            return image.convert("RGBA")
        return image.convert("RGB")

    return image.convert("RGB")


def convert_and_rename_images(
    input_folder: Path,
    output_folder: Path,
    output_format: str,
    prefix: str,
    start_index: int,
    recursive: bool,
) -> None:
    """Convert supported images and save them with sequential filenames."""
    if not input_folder.exists():
        raise FileNotFoundError(
            f"Input folder does not exist: {input_folder}"
        )

    output_folder.mkdir(parents=True, exist_ok=True)
    image_files = find_image_files(input_folder, recursive)

    if not image_files:
        print("No images found.")
        return

    normalized_format = output_format.lower().replace(".", "")
    if normalized_format not in FORMAT_MAP:
        raise ValueError("Supported formats: jpg, jpeg, png, webp")

    pillow_format = FORMAT_MAP[normalized_format]
    extension = (
        "jpg" if normalized_format in {"jpg", "jpeg"} else normalized_format
    )

    converted_count = 0
    failed_files: list[tuple[Path, str]] = []

    for index, image_path in enumerate(image_files, start=start_index):
        output_name = f"{prefix}_{index:03d}.{extension}"
        output_path = output_folder / output_name

        try:
            with Image.open(image_path) as image:
                prepared_image = prepare_image_for_format(
                    image,
                    pillow_format,
                )
                save_options: dict[str, int | bool] = {}
                if pillow_format == "JPEG":
                    save_options = {"quality": 95, "optimize": True}

                prepared_image.save(
                    output_path,
                    format=pillow_format,
                    **save_options,
                )
                converted_count += 1
        except Exception as error:
            failed_files.append((image_path, str(error)))

    print(f"Converted images: {converted_count}")
    print(f"Output folder: {output_folder}")

    if failed_files:
        print("\nFailed files:")
        for file_path, error in failed_files:
            print(f"{file_path}: {error}")


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Convert and rename images.")
    parser.add_argument("input_folder", type=Path)
    parser.add_argument("output_folder", type=Path)
    parser.add_argument("--format", default="jpg")
    parser.add_argument("--prefix", default="owl")
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--recursive", action="store_true")
    return parser.parse_args()


def main() -> None:
    """Run the image conversion command."""
    args = parse_args()
    convert_and_rename_images(
        input_folder=args.input_folder,
        output_folder=args.output_folder,
        output_format=args.format,
        prefix=args.prefix,
        start_index=args.start_index,
        recursive=args.recursive,
    )


if __name__ == "__main__":
    main()
