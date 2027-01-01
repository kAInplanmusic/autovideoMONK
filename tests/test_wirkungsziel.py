"""Wirkungsziel setzt wenige vorhandene Mittel passend ein."""
from monk import plan as pl


def test_spannend_wird_erkannt():
    assert pl.wirkungsziel("mach es spannend") == "spannend"
    assert pl.wirkungsziel("ein emotionales Video") == "gefuehlvoll"
    assert pl.wirkungsziel("Tutorial zum Lernen") == "lernen"
    assert pl.wirkungsziel("für Social Media") == "social"
    assert pl.wirkungsziel("eine Werbung") == "werbung"
    assert pl.wirkungsziel("normales Video") is None


def test_tabelle_hat_hoechstens_drei_je_ziel():
    for z, ein in pl.ZIEL_EINSTELLUNG.items():
        assert len(ein) <= 3, z
