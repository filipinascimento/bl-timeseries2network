#!/usr/bin/env python
"""Convert one parcel-by-time series file into a Brainlife network."""

import json
from pathlib import Path
import sys

import jgf
from nilearn import connectome
import numpy as np
import pandas as pd


METHODS = ("correlation", "covariance", "partial correlation", "precision")


def main(config_filename="config.json"):
    with open(config_filename) as fd:
        config = json.load(fd)
    method = config.get("method", "correlation")
    if method == "tangent":
        raise ValueError(
            "Tangent connectivity needs a group of subjects or a separately fitted group reference. "
            "This app accepts one TSV; use correlation, covariance, partial correlation or precision."
        )
    if method not in METHODS:
        raise ValueError("Unsupported method: {!r}. Choose {}.".format(method, ", ".join(METHODS)))

    with open(config["json"]) as fd:
        metadata = json.load(fd)
    series = pd.read_csv(config["tsv"], sep="\t")
    values = series.to_numpy(dtype=float)
    if values.shape[0] < 2 or values.shape[1] == 0 or not np.isfinite(values).all():
        raise ValueError("The TSV must contain at least two observations and finite numeric data.")
    if not isinstance(metadata, list) or len(metadata) != len(series.columns) or not all(
        isinstance(row, dict) for row in metadata
    ):
        raise ValueError("The metadata must include one JSON object per TSV column, in column order.")

    nodes = {"label": list(series.columns)}
    metadata_keys = {key for row in metadata for key in row}
    metadata_label = "metadata_label"
    while metadata_label in metadata_keys:
        metadata_label = "_" + metadata_label
    for idx, row in enumerate(metadata):
        for key, value in row.items():
            if key == "label":
                # Keep the TSV labels as node identities, and leave other metadata intact.
                nodes.setdefault(metadata_label, {})[idx] = value
            else:
                nodes.setdefault(key, {})[idx] = value

    matrix = connectome.ConnectivityMeasure(kind=method).fit_transform([values])[0]
    np.fill_diagonal(matrix, 0)
    if not np.isfinite(matrix).all():
        raise ValueError("Connectivity produced non-finite values; check for constant or degenerate signals.")
    output = Path("output")
    output.mkdir(exist_ok=True)
    jgf.conmat.save(
        [matrix], str(output / "network.json.gz"), compressed=True,
        label="network", networkProperties={"type": method}, nodeProperties=nodes,
        # jgf cannot serialize a matrix's weight array when there are no edges.
        weight="weight" if np.any(matrix) else None,
    )


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else "config.json")
    except (KeyError, TypeError, ValueError) as exc:
        raise SystemExit(f"Cannot convert time series: {exc}")
