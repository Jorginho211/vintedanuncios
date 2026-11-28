from __future__ import annotations

import pytest

from vinted_anuncios.shared.sizes import (
    SizeError,
    matches_vinted_size,
    size_for,
)


@pytest.mark.parametrize(
    ("width_cm", "expected"),
    [
        (31.5, "W23 | ES34"),
        (32.49, "W23 | ES34"),
        (32.5, "W24 | ES34"),
        (34.0, "W25 | ES36"),
        (39.5, "W31 | ES42"),
        (40.0, "W31 | ES42"),
        (42.0, "W33 | ES44"),
        (45.5, "W38 | ES48"),
        (49.5, "W42 | ES52"),
        (51.49, "W42 | ES52"),
    ],
)
def test_tabla_de_pantalones(width_cm: float, expected: str) -> None:
    assert size_for("pants", width_cm) == expected


@pytest.mark.parametrize(
    ("width_cm", "expected"),
    [
        (20.0, "W23 | ES34"),
        (31.49, "W23 | ES34"),
        (51.5, "W42 | ES52"),
        (60.0, "W42 | ES52"),
    ],
)
def test_recorte_de_pantalon_fuera_de_tabla(width_cm: float, expected: str) -> None:
    assert size_for("pants", width_cm) == expected


@pytest.mark.parametrize(
    ("width_cm", "expected"),
    [
        (45.0, "XS"),
        (48.99, "XS"),
        (49.0, "S"),
        (52.5, "S"),
        (53.0, "M"),
        (56.5, "M"),
        (57.0, "L"),
        (60.5, "L"),
        (61.0, "XL"),
        (64.5, "XL"),
        (65.0, "XXL"),
        (68.5, "XXL"),
    ],
)
def test_bandas_de_ancho_de_ropa_superior(width_cm: float, expected: str) -> None:
    assert size_for("top", width_cm, 70.0) == expected


@pytest.mark.parametrize(
    ("width_cm", "expected"),
    [
        (20.0, "XS"),
        (44.99, "XS"),
        (69.0, "XXL"),
        (80.0, "XXL"),
    ],
)
def test_recorte_de_top_fuera_de_tabla(width_cm: float, expected: str) -> None:
    assert size_for("top", width_cm, 70.0) == expected


def test_top_ignora_el_largo() -> None:
    assert size_for("top", 45.0) == "XS"
    assert size_for("top", 60.0, 20.0) == "L"


def test_tipo_de_talla_desconocido() -> None:
    with pytest.raises(SizeError, match="desconocido"):
        size_for("shorts", 40.0, 70.0)


@pytest.mark.parametrize(
    ("option", "expected"),
    [
        ("W32", True),
        ("ES42", True),
        ("ES 42", True),
        ("W32 / ES42", True),
        ("talla 42", False),
        ("W30", False),
    ],
)
def test_opciones_de_vinted_para_talla_de_pantalon(option: str, expected: bool) -> None:
    assert matches_vinted_size("W32 | ES42", option) is expected


@pytest.mark.parametrize(
    ("size", "option", "expected"),
    [
        ("M", "M", True),
        ("M", "m", True),
        ("M", "Mujer", False),
        ("M", "L", False),
        ("XXL", "XXL", True),
        ("XXL", "XL", False),
    ],
)
def test_opciones_de_vinted_para_talla_superior(size: str, option: str, expected: bool) -> None:
    assert matches_vinted_size(size, option) is expected
