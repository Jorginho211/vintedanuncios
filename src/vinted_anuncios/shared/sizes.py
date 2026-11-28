from __future__ import annotations

import re
from typing import Literal

SizeKind = Literal["pants", "top"]

SIZE_KINDS: frozenset[str] = frozenset({"pants", "top"})

# Pantalones: (mínimo, máximo exclusivo, W, ES), con ancho plano en centímetros.
# La ES se toma literalmente de la tabla acordada; no se deriva de la W.
# Fuera de la tabla se recorta a la primera o a la última fila.
_PANTS_RANGES: tuple[tuple[float, float, int, int], ...] = (
    (31.5, 32.5, 23, 34),
    (32.5, 33.5, 24, 34),
    (33.5, 34.5, 25, 36),
    (34.5, 35.5, 26, 36),
    (35.5, 36.5, 27, 38),
    (36.5, 37.5, 28, 38),
    (37.5, 38.5, 29, 40),
    (38.5, 39.5, 30, 40),
    (39.5, 40.5, 31, 42),
    (40.5, 41.5, 32, 42),
    (41.5, 42.5, 33, 44),
    (42.5, 43.5, 34, 44),
    (43.5, 44.5, 35, 46),
    (44.5, 45.5, 36, 46),
    (45.5, 47.5, 38, 48),
    (47.5, 49.5, 40, 50),
    (49.5, 51.5, 42, 52),
)

# Tops: bandas de ancho (pecho plano) en centímetros, con máximo exclusivo.
# Solo cuenta el ancho; el largo se acepta por compatibilidad pero se ignora.
# Fuera de la tabla se recorta a XS o a XXL.
_TOP_WIDTH_BANDS: tuple[tuple[float, float, str], ...] = (
    (45.0, 49.0, "XS"),
    (49.0, 53.0, "S"),
    (53.0, 57.0, "M"),
    (57.0, 61.0, "L"),
    (61.0, 65.0, "XL"),
    (65.0, 69.0, "XXL"),
)

_NON_ALNUM_RE = re.compile(r"[^\w]+", re.UNICODE)


class SizeError(ValueError):
    """El tipo de talla no es conocido."""


def size_for(kind: str, width_cm: float, length_cm: float | None = None) -> str:
    """Devuelve la talla para una prenda medida en centímetros.

    Los rangos son intervalos ``[mínimo, máximo)``; fuera de tabla se recorta a
    la talla extrema, sin redondear a la banda más cercana. El largo se acepta
    por compatibilidad, pero las tablas actuales solo usan el ancho.
    """
    if kind == "pants":
        for minimum, maximum, waist, eswait in _PANTS_RANGES:
            if minimum <= width_cm < maximum:
                return f"W{waist} | ES{eswait}"
        extreme = _PANTS_RANGES[0] if width_cm < _PANTS_RANGES[0][0] else _PANTS_RANGES[-1]
        return f"W{extreme[2]} | ES{extreme[3]}"

    if kind == "top":
        for minimum, maximum, label in _TOP_WIDTH_BANDS:
            if minimum <= width_cm < maximum:
                return label
        extreme_band = (
            _TOP_WIDTH_BANDS[0] if width_cm < _TOP_WIDTH_BANDS[0][0] else _TOP_WIDTH_BANDS[-1]
        )
        return extreme_band[2]

    raise SizeError(f"Tipo de talla desconocido: {kind!r}")


def _normalize(value: str) -> str:
    """Deja `W32 | ES42` como `w32es42` para comparar opciones de Vinted."""
    return _NON_ALNUM_RE.sub("", value.casefold())


def matches_vinted_size(size: str, option_text: str) -> bool:
    """Comprueba si una opción del desplegable representa la talla calculada.

    Para tallas con dos formatos (``W32`` y ``ES42``) se admite que la opción
    contenga cualquiera de los dos. Para tallas de una sola etiqueta (``M``,
    ``XXL``) se exige coincidencia exacta para no confundirlas con otras palabras.
    """
    candidates = tuple(normalized for part in size.split("|") if (normalized := _normalize(part)))
    option = _normalize(option_text)
    if option in candidates:
        return True
    return len(candidates) > 1 and any(candidate in option for candidate in candidates)
