# inscopix_recovery — Recovery Script for Corrupt `.isxd` Files

This script recovers nVista 3 and nVoke 2 movies whose JSON footer is missing or corrupt. It reads the raw frame data from the original file and writes a new, valid `.isxd` file with freshly generated metadata.

---

## Table of Contents

- [inscopix\_recovery — Recovery Script for Corrupt `.isxd` Files](#inscopix_recovery--recovery-script-for-corrupt-isxd-files)
  - [Table of Contents](#table-of-contents)
  - [How it works](#how-it-works)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
    - [Step 1 – Install Miniconda](#step-1--install-miniconda)
    - [Step 2 – Install Inscopix Data Processing (IDPS)](#step-2--install-inscopix-data-processing-idps)
    - [Step 3 – Set up the conda environment](#step-3--set-up-the-conda-environment)
    - [Platform paths for macOS / Linux](#platform-paths-for-macos--linux)
  - [Configuration](#configuration)
  - [Usage](#usage)
    - [Option A – Use `config.yaml` (recommended)](#option-a--use-configyaml-recommended)
    - [Option B – Pass file paths on the command line](#option-b--pass-file-paths-on-the-command-line)
  - [Optional command-line arguments](#optional-command-line-arguments)

---

## How it works

- The raw frame data is read directly from the corrupt file, bypassing the missing footer.
- The number of frames is estimated from the file size and the frame resolution.
- The recording start time is inferred from the file name (format `20YY-MM-DD-HH-MM-SS`) or supplied manually.
- A new `.isxd` file is written with the recovered frames and freshly generated (otherwise empty) metadata.

> **Before running the script**, always make a backup copy of the file you want to recover.

---

## Prerequisites

| Requirement | Notes |
|---|---|
| ~30 GB free disk space | Output file will be roughly the same size as the input |
| Python 3.8 (via conda) | Managed through the provided `environment.yml` |
| Inscopix IDPS | Required to install the `isx` Python package |
| Admin rights | Required to create the conda environment — pip must build the `isx` package from inside `C:\Program Files` |

---

## Installation

### Step 1 – Install Miniconda

Miniconda is a minimal Python environment manager. If you already have Anaconda or Miniconda installed, skip to [Step 2](#step-2--install-inscopix-data-processing-idps).

1. Go to the [Miniconda download page](https://docs.conda.io/en/latest/miniconda.html) and download the **Windows 64-bit** installer (`.exe`).
2. Run the installer. When asked:
   - Accept the license agreement.
   - Choose **Just Me** (recommended) for the installation type.
   - Leave the default installation path unless you have a reason to change it.
   - Check **"Add Miniconda3 to my PATH environment variable"** — or note the install path so you can open *Anaconda Prompt* from the Start menu instead.
3. Once installed, open **Anaconda Prompt** (search for it in the Start menu) and verify the installation:
   ```powershell
   conda --version
   ```

---

### Step 2 – Install Inscopix Data Processing (IDPS)

Download and install IDPS from one of the following locations:

- **Inscopix website**: https://www.inscopix.com/software-analysis
- **Basel network drive**: `\\unibasel.ads.unibas.ch\bz\RG Donato\Group\Resources\Software\Inscopix`

Note the installation directory — you may need it in Step 3 if IDPS is not at the default path. Common default paths:

| Platform | Default `install_dir` |
|---|---|
| Windows | `C:\Program Files\Inscopix\Data Processing` |
| macOS | `/Applications/Inscopix Data Processing` |
| Linux | `/opt/Inscopix/Data Processing.linux` |

---

### Step 3 – Set up the conda environment

**If IDPS is not at the default path**, edit the pip path in `environment.yml` and the `idps_dir` key in `config.yaml` to match your installation directory before running the commands below.

Open **Anaconda Prompt as Administrator** (right-click → *Run as administrator*) and run:

```powershell
cd "C:\path\to\inscopix_recovery"
conda env create -f environment.yml
```

This creates the `isxenv` environment and installs the `isx` Python package from your IDPS directory via pip. Admin rights are required so pip can build the package from inside `C:\Program Files`.

After the environment is created, **copy the native DLLs** (required once — the `isx` package loads them from the `site-packages` folder at runtime):

```powershell
conda activate isxenv
$idps = "C:\Program Files\Inscopix\Data Processing"
$site = python -c "import site; print([d for d in site.getsitepackages() if 'site-packages' in d][0])"
Get-ChildItem "$idps\*.dll" | ForEach-Object { Copy-Item $_.FullName $site -Force }
```

Verify the installation:

```powershell
python -c "import isx; print('isx', isx.__version__)"
```

If you see a version number the environment is ready. If the import fails with a missing DLL error, install the [Visual C++ Redistributable (x64)](https://learn.microsoft.com/en-US/cpp/windows/latest-supported-vc-redist) and retry.

> **Note**: the recovery script automatically adds the IDPS directory to the Windows DLL search path before importing `isx`, so no PATH changes are needed after this one-time setup.

---

### Platform paths for macOS / Linux

| Platform | Path to set in the `environment.yml` pip section |
|---|---|
| macOS | `"<install_dir>/Inscopix Data Processing.app/Contents/API/Python"` |
| Linux | `"<install_dir>/Inscopix Data Processing.linux/Contents/API/Python"` |

On macOS/Linux the native libraries are co-located with the package so no DLL copy step is needed.

---

## Configuration

All settings are stored in `config.yaml`, located next to the recovery script. Edit this file before running the script.

The `input` and `output` keys accept either a **single file path** (string) or a **list of file paths** for batch recovery — the script detects the type automatically. When `input`/`output` are set in `config.yaml` they take full precedence over any command-line positional arguments.

**Single file:**

```yaml
input:  "D:/data/2024-01-15-10-30-00_video.isxd"
output: "D:/data/2024-01-15-10-30-00_video_recovered.isxd"

period_msecs: 50      # 50 ms = 20 Hz  |  100 ms = 10 Hz

resolution:
  height: 800         # frame height in pixels
  width:  1280        # frame width  in pixels

force: false          # set to true to skip the validity check
timestamp_secs: null  # Unix epoch seconds; null = infer from filename
```

**Batch mode (multiple files) — same keys, just use a list:**

```yaml
input:
  - "D:/data/recording_01.isxd"
  - "D:/data/recording_02.isxd"
  - "D:/data/recording_03.isxd"

output:
  - "D:/data/recording_01_recovered.isxd"
  - "D:/data/recording_02_recovered.isxd"
  - "D:/data/recording_03_recovered.isxd"
```

> **Note on resolution**: The default is 800 × 1280 (nVista 3 / nVoke 2 standard). The same resolution is applied to all files in a batch.

Any value set in `config.yaml` can be overridden on the command line (see [Optional command-line arguments](#optional-command-line-arguments)).

---

## Usage

Make sure the `isxenv` environment is active before running the script:

```powershell
conda activate isxenv
```

### Option A – Use `config.yaml` (recommended)

Set `input` and `output` in `config.yaml` (single path or list), then run:

```powershell
python recovernv3_20211123.py
```

### Option B – Pass file paths on the command line

```powershell
python recovernv3_20211123.py path\to\input.isxd path\to\output_recovered.isxd
```

Command-line arguments are used only when `input`/`output` are not set in `config.yaml`.  
> **Note**: batch mode (multiple files) is only available through `config.yaml`.

---

## Optional command-line arguments

| Argument | Default | Description |
|---|---|---|
| `input_file` | `config.yaml → input` | Path to the corrupt `.isxd` file (single file, CLI only) |
| `output_file` | `config.yaml → output` | Path for the recovered `.isxd` file (single file, CLI only) |
| `-p` / `--period_msecs` | `50` | Frame period in milliseconds (50 = 20 Hz, 100 = 10 Hz) |
| `-f` / `--force` | `false` | Run recovery even if the file already has a valid footer |
| `-t` / `--timestamp_secs` | inferred from filename | Recording start time as a Unix epoch timestamp |

> For batch recovery, set `input` and `output` as lists in `config.yaml` — this is not available via the command line.

**Examples**

Recover at 10 Hz:
```powershell
python recovernv3_20211123.py input.isxd output.isxd --period_msecs 100
```

Force recovery of a file that already has a footer:
```powershell
python recovernv3_20211123.py input.isxd output.isxd --force
```

Specify a custom start time:
```powershell
python recovernv3_20211123.py input.isxd output.isxd --timestamp_secs 1580120183
```

Show built-in help:
```powershell
python recovernv3_20211123.py -h
```

