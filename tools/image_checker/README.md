# Image dataset preparation utilities

These small command-line tools support basic image-dataset preparation. They are
independent of the MRF segmentation pipeline and do not process tomography
volumes as part of the segmentation workflow.

Install the repository requirements before using them:

```bash
python -m pip install -r requirements.txt
```

## `dataset_checker.py`

Recursively inspects a dataset folder and writes:

- a Markdown summary of file counts, extensions, color modes, resolutions, and
  suggested cleaning actions;
- a CSV containing corrupted files, images below the requested dimensions,
  non-RGB images, exact duplicate groups, and possible visual duplicate groups.

Exact duplicates use SHA-256 file hashes. Possible visual duplicates use a
simple average image hash and require manual review.

Input: a folder containing images, including nested folders.

Outputs: `dataset_report.md` and `dataset_issues.csv` in the current working
directory by default. Alternative output paths can be supplied.

```bash
python tools/image_checker/dataset_checker.py path/to/data

python tools/image_checker/dataset_checker.py path/to/data \
  --min-width 256 \
  --min-height 256 \
  --report path/to/dataset_report.md \
  --issues path/to/dataset_issues.csv
```

## `clean_dataset.py`

Selects files using duplicate groups from `dataset_issues.csv`, an exact-size
filter, a smaller-than filter, or a combination of these rules. For duplicate
groups, it keeps the first existing file listed in the CSV and selects the
remaining files.

The default action moves selected files to `removed_images/`. Use
`--backup-folder` to choose another location such as `removed_duplicates/`.
Top-level images are checked by default; `--recursive` includes nested folders.

Always review a dry run before moving or deleting files:

```bash
python tools/image_checker/clean_dataset.py path/to/data \
  --issues path/to/dataset_issues.csv \
  --exact-duplicates \
  --backup-folder path/to/removed_duplicates \
  --dry-run
```

Size-based examples:

```bash
python tools/image_checker/clean_dataset.py path/to/data \
  --exact-size 216x216 \
  --dry-run

python tools/image_checker/clean_dataset.py path/to/data \
  --smaller-than 100x100 \
  --recursive \
  --dry-run
```

Remove `--dry-run` to perform the operation. `--action delete` permanently
deletes selected files instead of moving them.

## `convert_and_rename_images.py`

Converts supported images to JPG, PNG, or WebP and writes sequential names such
as `image_001.jpg`. JPEG conversion places transparent images on a white
background. Input files are sorted before numbering. Top-level images are
processed by default; `--recursive` includes nested folders.

Input: a folder of source images.

Output: a separate destination folder containing converted and renamed images.

```bash
python tools/image_checker/convert_and_rename_images.py \
  path/to/input_images \
  path/to/output_images \
  --format jpg \
  --prefix image \
  --start-index 1
```

Existing destination filenames may be overwritten, matching the original
utility behavior.

## Data and licensing

Raw images, prepared image datasets, and removed-duplicate folders are not
included in this repository. The `.gitignore` excludes the tool's common data,
generated-report, image, and removed-file locations.

Image licensing and redistribution rights must be checked separately before
using or publishing any dataset. These utilities do not perform license checks.
