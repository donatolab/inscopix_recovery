"""
This module contains an example that demonstrates how to recover nvista 3
and nvoke 2 movies that cannot be read because they are missing their JSON
footer of metadata.
"""

import os
import argparse
import datetime
import textwrap
import re
from pathlib import Path

import yaml

import tqdm
import numpy as np

# On Windows (Python 3.8+) add the IDPS install dir to the DLL search path
# before importing isx, so ctypes can resolve isxpublicapi.dll and its
# transitive native dependencies without requiring them to be on system PATH.
def _add_idps_dll_directory():
    if not hasattr(os, 'add_dll_directory'):
        return  # not Windows or Python < 3.8
    idps_dir = r'C:\Program Files\Inscopix\Data Processing'
    try:
        _cfg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.yaml')
        if os.path.isfile(_cfg_path):
            with open(_cfg_path, 'r') as _fh:
                _raw = yaml.safe_load(_fh) or {}
            idps_dir = _raw.get('idps_dir', idps_dir)
    except Exception:
        pass
    if os.path.isdir(idps_dir):
        os.add_dll_directory(idps_dir)

_add_idps_dll_directory()

import isx

# ---------------------------------------------------------------------------
# Default config path (relative to this script)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.yaml')


def load_config(config_path=DEFAULT_CONFIG):
    """Load configuration from a YAML file.

    Returns an empty dict if the file does not exist or cannot be parsed.
    """
    if not os.path.isfile(config_path):
        return {}
    with open(config_path, 'r') as fh:
        cfg = yaml.safe_load(fh) or {}
    return cfg

def get_timing_and_spacing(input_file, period, start_timestamp, num_pixels=(800, 1280)):
    """Derive timing and spacing metadata from an nVista 3 / nVoke 2 raw file.

    Parameters
    ----------
    input_file : str
        Path to the raw .isxd file.
    period : isx.core.Duration
        Frame period.
    start_timestamp : int or None
        Unix epoch start time in seconds.  ``None`` infers the time from the
        file name.
    num_pixels : tuple of (int, int)
        Frame resolution as ``(height, width)``.  Defaults to ``(800, 1280)``.
    """
    # 20yy-mm-dd-hh-mm-ss
    date_pattern = re.compile('20\d{2}(-\d{2}){5}')

    # num_pixels passed as argument (default 800 x 1280)
    spacing = isx.core.Spacing(num_pixels=num_pixels)
    pixel_size = isx._internal.IsxRatio(3, 1)
    spacing._impl.pixel_width = pixel_size
    spacing._impl.pixel_height = pixel_size

    total_num_pixels = np.prod(num_pixels)
    frame_size_bytes = 2 * total_num_pixels
    header_size_bytes = 5120
    footer_size_bytes = header_size_bytes
    frame_size_bytes_with_hf = (frame_size_bytes + header_size_bytes + footer_size_bytes)
    num_frames = os.stat(input_file).st_size // frame_size_bytes_with_hf
    input_file_base = os.path.basename(input_file)

    if not start_timestamp:
        parsed_date = date_pattern.search(input_file_base)[0]
        start_dt = datetime.datetime.strptime(parsed_date + '-+0000', '%Y-%m-%d-%H-%M-%S-%z')
        start_timestamp = start_dt.timestamp()

    start_time = isx.core.Time._from_secs_since_epoch(isx.core.Duration.from_secs(start_timestamp))
    print("Start time is : ", start_time)
    timing = isx.core.Timing(num_samples=num_frames, period=period, start=start_time)

    return timing, spacing, frame_size_bytes, header_size_bytes, footer_size_bytes


def recover_nv3_movie(input_file, output_file, period, force, start_timestamp, num_pixels=(800, 1280)):
    """Recover frames from a corrupt nVista 3 / nVoke 2 movie file.

    Parameters
    ----------
    input_file : str
        Path to the corrupt .isxd file.
    output_file : str
        Path for the recovered output .isxd file.
    period : isx.core.Duration
        Frame period.
    force : bool
        When ``True``, run recovery even if the file already has a valid footer.
    start_timestamp : int or None
        Unix epoch start time in seconds.  ``None`` infers the time from the
        file name.
    num_pixels : tuple of (int, int)
        Frame resolution as ``(height, width)``.
    """

    read_failed = False
    try:
        isx.Movie.read(input_file)
    except Exception as e:
        read_failed = True

    if not read_failed and not force:
        raise Exception("Movie file has valid footer. Use --force to run recovery script anyway.")

    timing, spacing, frame_size_bytes, header_size_bytes, footer_size_bytes = get_timing_and_spacing(input_file, period, start_timestamp, num_pixels=num_pixels)
    output_movie = isx.io.Movie.write(output_file, timing, spacing, np.uint16)
    with tqdm.tqdm(total=timing.num_samples) as pbar:
        with open(input_file,  'rb') as f:
            for i in range(timing.num_samples):
                f.seek(header_size_bytes, 1)
                frame_bytes = f.read(frame_size_bytes)
                frame = np.frombuffer(frame_bytes, dtype=np.uint16).reshape(spacing.num_pixels)
                output_movie.set_frame_data(i, frame)
                f.seek(footer_size_bytes, 1)
                pbar.update(1)
    output_movie.flush()


def main():
    """Read one or more corrupt nVista 3 / nVoke 2 movie files and write recovered copies.

    Default values for all arguments are loaded from ``config.yaml`` (located
    next to this script).  Any argument passed on the command line takes
    precedence over the config file.

    The ``input`` and ``output`` keys in ``config.yaml`` accept either a single
    file path (string) or a list of file paths for batch recovery.  The script
    detects the type automatically — no separate variable is needed.  When
    ``input`` / ``output`` are set in the config they take full precedence over
    any positional command-line arguments.
    """
    cfg = load_config()
    parser = argparse.ArgumentParser(
            description=textwrap.dedent("""
            Recovers an nVista 3 or nVoke 2 movie that has a missing or corrupt JSON
            footer by writing a new file with the same raw frame data and freshly
            generated metadata.

            Default values for all settings are read from config.yaml (located next to
            this script).  Any argument supplied on the command line overrides the
            corresponding config.yaml value.

            How it works
            ------------
            - The start timestamp is inferred from the file name (format
              20YY-MM-DD-HH-MM-SS) or provided via --timestamp_secs.
            - The number of frames is estimated from the file size given the
              frame resolution set in config.yaml (default 1280 x 800).
            - The frame period defaults to 50 ms (20 Hz) and can be changed with
              --period_msecs or via config.yaml.
            - All other metadata fields will be empty/default.

            Example
            -------
            Recover a file at 10 Hz (100 ms period):

              python recovernv3_20211123.py input.isxd output.isxd --period_msecs 100

            Or set input_file / output_file in config.yaml and run without arguments:

              python recovernv3_20211123.py

            Arguments
            ---------
            """),
            formatter_class=argparse.RawDescriptionHelpFormatter
    )
    # ---- positional arguments (fall back to config.yaml 'input'/'output' if omitted) ----
    parser.add_argument(
            'input_file', type=str, nargs='?', default=None,
            help='Path to the corrupt .isxd file (single file). '
                 'Ignored when input/output lists are set in config.yaml.')
    parser.add_argument(
            'output_file', type=str, nargs='?', default=None,
            help='Path for the recovered .isxd file (single file). '
                 'Ignored when input/output lists are set in config.yaml.')

    # ---- optional arguments (fall back to config.yaml if omitted) -----------
    parser.add_argument(
            '-p', '--period_msecs', required=False,
            default=cfg.get('period_msecs', 50), type=int,
            help='Frame period in milliseconds. Default: %(default)s ms.')
    parser.add_argument(
            '-f', '--force', action='store_true',
            default=bool(cfg.get('force', False)),
            help='Force recovery even if the file already has a valid footer.')
    parser.add_argument(
            '-t', '--timestamp_secs', required=False,
            default=cfg.get('timestamp_secs') or None, type=int,
            help='Start time as a Unix epoch timestamp in seconds (e.g. 1580120183). '
                 'If omitted, the start time is inferred from the file name.')

    # ---- resolution (config.yaml only, no CLI argument) ---------------------
    res = cfg.get('resolution', {})
    num_pixels = (
        int(res.get('height', 800)),
        int(res.get('width',  1280)),
    )

    args = parser.parse_args()

    # ------------------------------------------------------------------
    # Resolve file pairs from config.yaml 'input'/'output' or CLI args
    # ------------------------------------------------------------------
    def _to_list(val):
        """Return val as a non-empty list of normalized path strings, or [] if empty/None."""
        if isinstance(val, list):
            return [str(Path(v)) for v in val if v]
        if val and str(val).strip():
            return [str(Path(str(val).strip()))]
        return []

    cfg_inputs  = _to_list(cfg.get('input'))
    cfg_outputs = _to_list(cfg.get('output'))

    if cfg_inputs:
        # config.yaml takes full precedence (single path or list)
        if len(cfg_inputs) != len(cfg_outputs):
            parser.error(
                'input and output in config.yaml must resolve to the same number of paths '
                f'(got {len(cfg_inputs)} input(s) and {len(cfg_outputs)} output(s))'
            )
        file_pairs = list(zip(cfg_inputs, cfg_outputs))
    else:
        # Fall back to CLI positional arguments
        if not args.input_file:
            parser.error('input_file is required (pass it on the command line, '
                         'or set input / output in config.yaml)')
        if not args.output_file:
            parser.error('output_file is required (pass it on the command line, '
                         'or set input / output in config.yaml)')
        file_pairs = [(args.input_file, args.output_file)]

    period = isx.core.Duration.from_msecs(args.period_msecs)

    for idx, (in_file, out_file) in enumerate(file_pairs, start=1):
        if len(file_pairs) > 1:
            print(f'\n[{idx}/{len(file_pairs)}] {os.path.basename(in_file)}')
        recover_nv3_movie(
            in_file,
            out_file,
            period=period,
            force=args.force,
            start_timestamp=args.timestamp_secs,
            num_pixels=num_pixels,
        )


if __name__ == '__main__':
    main()
