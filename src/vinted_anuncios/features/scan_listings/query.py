from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ...shared.config import Config
from ...shared.metadata import CaptionError, parse_caption_from_filename
from ...shared.models import Caption

IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png"})
UNSUPPORTED_IMAGE_SUFFIXES = frozenset({".heic", ".heif"})
RECORDINGS_DIR_NAME = "recordings"


class ScanError(ValueError):
    """Una carpeta no se pudo convertir en anuncio."""


def form_category_from(config_category: str) -> str:
    """Quita el sufijo de configuración: `Cortavientos.General` -> `Cortavientos`."""
    return config_category.split(".", 1)[0]


@dataclass(frozen=True, slots=True)
class ScanListings:
    """Consulta: resolver los anuncios pendientes desde el árbol de ``Data``."""

    data_dir: Path
    config: Config
    account: str | None = None


def subdirectories(path: Path) -> list[Path]:
    return sorted(
        item for item in path.iterdir() if item.is_dir() and not item.name.startswith(".")
    )


def account_directories(data_dir: Path) -> list[Path]:
    """Carpetas de cuenta en Data, sin la grabación compartida de pruebas manuales."""
    return [item for item in subdirectories(data_dir) if item.name != RECORDINGS_DIR_NAME]


def caption_and_image_from_images(images: tuple[Path, ...]) -> tuple[Caption, Path]:
    """Devuelve la caption y la imagen que la contiene (la primera válida)."""
    last_error = "ninguna imagen en la carpeta"
    for image in images:
        try:
            return parse_caption_from_filename(image), image
        except CaptionError as exc:
            last_error = str(exc)
    raise ScanError(f"ningún archivo tiene una caption válida en el nombre: {last_error}")


__all__ = [
    "IMAGE_SUFFIXES",
    "RECORDINGS_DIR_NAME",
    "UNSUPPORTED_IMAGE_SUFFIXES",
    "account_directories",
    "ScanError",
    "form_category_from",
    "ScanListings",
    "caption_and_image_from_images",
    "subdirectories",
]
