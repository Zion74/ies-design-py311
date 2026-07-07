from __future__ import annotations

import os


NUMERIC_THREAD_DEFAULTS = {
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}


def configure_single_threaded_numerics() -> None:
    for name, value in NUMERIC_THREAD_DEFAULTS.items():
        os.environ.setdefault(name, value)
