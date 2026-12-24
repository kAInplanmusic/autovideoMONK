"""Gilt für alle Tests."""
import os

import pytest


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    """Einstellungen, die ein Test setzt, dürfen den nächsten nicht treffen. monk merkt sich gelesene Einstellungen im laufenden Programm."""
    vorher = dict(os.environ)
    try:
        return (yield)
    finally:
        for k in set(os.environ) - set(vorher) - {"PYTEST_CURRENT_TEST"}:
            del os.environ[k]
        os.environ.update(vorher)
