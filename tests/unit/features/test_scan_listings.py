from __future__ import annotations

import json
from pathlib import Path

from vinted_anuncios.features.scan_listings.handler import handle
from vinted_anuncios.features.scan_listings.query import ScanListings
from vinted_anuncios.shared.config import load_config
from vinted_anuncios.shared.models import ScanResult


def _prepare(tmp_path: Path, *, image_name: str | None = "25;45x70;Levis;501.JPG") -> Path:
    data_dir = tmp_path / "Data"
    folder = data_dir / "Cuenta A" / "Cortavientos.General" / "Anuncio 1"
    folder.mkdir(parents=True)
    (data_dir / "config.json").write_text(
        json.dumps(
            {
                "Cortavientos.General": {
                    "size": "top",
                    "default": "Título por defecto",
                    "levis": "Título Levis",
                }
            }
        ),
        encoding="utf-8",
    )
    (data_dir / "description.txt").write_text(
        "Descripción común, talla {{TALLA}}", encoding="utf-8"
    )
    if image_name is not None:
        (folder / image_name).write_bytes(b"foto")
    return folder


def _scan(tmp_path: Path) -> ScanResult:
    data_dir = tmp_path / "Data"
    return handle(ScanListings(data_dir=data_dir, config=load_config(data_dir)))


def test_scan_separa_categoria_de_config_y_de_formulario(tmp_path: Path) -> None:
    _prepare(tmp_path)
    result = _scan(tmp_path)
    assert result.errors == ()
    assert len(result.listings) == 1
    listing = result.listings[0]
    assert listing.account == "Cuenta A"
    assert listing.config_category == "Cortavientos.General"
    assert listing.form_category == "Cortavientos"
    assert listing.title == "Levis 501 Título Levis"
    assert listing.size == "XS"
    assert listing.description == "Descripción común, talla XS"
    assert listing.caption.model == "501"
    assert listing.caption.brand == "Levis"
    assert listing.caption.price == 25.0


def test_scan_sin_marca_no_anade_la_marca_por_defecto_al_titulo(tmp_path: Path) -> None:
    _prepare(tmp_path, image_name="25;45x70.JPG")

    result = _scan(tmp_path)

    assert result.errors == ()
    assert len(result.listings) == 1
    listing = result.listings[0]
    assert listing.caption.brand is None
    assert listing.title == "Título por defecto"


def test_scan_sin_caption_en_el_nombre_registra_error(tmp_path: Path) -> None:
    _prepare(tmp_path, image_name="foto.JPG")
    result = _scan(tmp_path)
    assert any("caption" in error for error in result.errors)


def test_scan_prueba_siguiente_imagen_si_la_primera_no_tiene_caption(tmp_path: Path) -> None:
    folder = _prepare(tmp_path, image_name="foto.JPG")
    caption_photo = folder / "20;45x70.JPG"
    caption_photo.write_bytes(b"foto")
    result = _scan(tmp_path)
    assert result.errors == ()
    assert len(result.listings) == 1
    assert result.listings[0].caption.price == 20.0
    assert result.listings[0].images == (caption_photo, folder / "foto.JPG")


def test_scan_pone_la_foto_con_caption_la_primera(tmp_path: Path) -> None:
    folder = _prepare(tmp_path, image_name=None)
    first = folder / "1.JPG"
    second = folder / "2.JPG"
    caption_photo = folder / "25;45x70;Levis;501.JPG"
    for photo in (caption_photo, second, first):
        photo.write_bytes(b"foto")

    result = _scan(tmp_path)

    assert result.errors == ()
    assert len(result.listings) == 1
    assert result.listings[0].images == (caption_photo, first, second)


def test_scan_conserva_el_orden_si_la_caption_ya_es_la_primera(tmp_path: Path) -> None:
    folder = _prepare(tmp_path, image_name=None)
    caption_photo = folder / "25;45x70;Levis;501.JPG"
    other = folder / "z.JPG"
    for photo in (caption_photo, other):
        photo.write_bytes(b"foto")

    result = _scan(tmp_path)

    assert result.errors == ()
    assert len(result.listings) == 1
    assert result.listings[0].images == (caption_photo, other)


def test_scan_rechaza_heic_con_mensaje_explicito(tmp_path: Path) -> None:
    folder = _prepare(tmp_path, image_name=None)
    (folder / "25;45x70;Levis;501.HEIC").write_bytes(b"foto")
    result = _scan(tmp_path)
    assert any("HEIC" in error and "JPEG" in error for error in result.errors)


def test_scan_ignora_config_y_description(tmp_path: Path) -> None:
    _prepare(tmp_path, image_name=None)
    result = _scan(tmp_path)
    assert any("imágenes" in error for error in result.errors)


def test_scan_calcula_talla_de_pantalon_y_resuelve_el_placeholder(tmp_path: Path) -> None:
    data_dir = tmp_path / "Data"
    folder = data_dir / "Cuenta A" / "Pantalones Anchos" / "Anuncio"
    folder.mkdir(parents=True)
    (data_dir / "config.json").write_text(
        json.dumps(
            {
                "Pantalones Anchos": {
                    "size": "pants",
                    "default": "Jeans baggy",
                }
            }
        ),
        encoding="utf-8",
    )
    (data_dir / "description.txt").write_text("Talla: {{TALLA}}", encoding="utf-8")
    (folder / "25;40x30.JPG").write_bytes(b"foto")

    result = _scan(tmp_path)

    assert result.errors == ()
    assert len(result.listings) == 1
    assert result.listings[0].size == "W31 | ES42"
    assert result.listings[0].description == "Talla: W31 | ES42"


def test_scan_recorta_talla_si_la_medida_esta_fuera_de_tabla(tmp_path: Path) -> None:
    _prepare(tmp_path, image_name="25;80x30.JPG")
    result = _scan(tmp_path)

    assert result.errors == ()
    assert len(result.listings) == 1
    assert result.listings[0].size == "XXL"
    assert result.listings[0].description == "Descripción común, talla XXL"


def test_scan_ignora_carpeta_recordings(tmp_path: Path) -> None:
    _prepare(tmp_path)
    recordings = tmp_path / "Data" / "recordings"
    recordings.mkdir()
    (recordings / "recording.json").write_text("{}", encoding="utf-8")
    nested = recordings / "extra"
    nested.mkdir()
    (nested / "25;45x70.JPG").write_bytes(b"foto")

    result = _scan(tmp_path)

    assert result.errors == ()
    assert len(result.listings) == 1
    assert result.listings[0].account == "Cuenta A"


def test_scan_filtra_por_account(tmp_path: Path) -> None:
    _prepare(tmp_path)
    data_dir = tmp_path / "Data"
    other = data_dir / "Otra" / "Cortavientos.General" / "Anuncio 2"
    other.mkdir(parents=True)
    (other / "25;45x70.JPG").write_bytes(b"foto")

    result = handle(ScanListings(data_dir=data_dir, config=load_config(data_dir), account="Otra"))

    assert result.errors == ()
    assert [listing.account for listing in result.listings] == ["Otra"]


def test_scan_account_inexistente_no_devuelve_listings(tmp_path: Path) -> None:
    _prepare(tmp_path)
    data_dir = tmp_path / "Data"

    result = handle(
        ScanListings(data_dir=data_dir, config=load_config(data_dir), account="NoExiste")
    )

    assert result.errors == ()
    assert result.listings == ()
