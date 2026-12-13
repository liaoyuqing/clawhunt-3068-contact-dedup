"""Test bootstrap: put the project root on sys.path and share the case data."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contact_dedup.cases import load_clusters, run_cluster  # noqa: E402


@pytest.fixture(scope="session")
def cluster_list():
    return load_clusters()


@pytest.fixture(scope="session")
def clusters(cluster_list):
    return {case.cluster_id: case for case in cluster_list}


@pytest.fixture(scope="session")
def results(clusters):
    return {cluster_id: run_cluster(case) for cluster_id, case in clusters.items()}
