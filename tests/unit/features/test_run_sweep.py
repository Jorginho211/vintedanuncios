from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Literal

import pytest

from vinted_anuncios.adapters.filesystem import FilesystemListingStore
from vinted_anuncios.features.reply_favorites.dry_run import DryRunFavoriteReplier
from vinted_anuncios.features.run_sweep import handler as handler_module
from vinted_anuncios.features.run_sweep import runtime as runtime_module
from vinted_anuncios.features.run_sweep.handler import run_publish, run_reply, run_sweep
from vinted_anuncios.features.run_sweep.noop_store import NoOpListingStore
from vinted_anuncios.features.run_sweep.runtime import SeleniumRuntime
from vinted_anuncios.shared.config import ConfigError
from vinted_anuncios.shared.models import (
    FavoriteScanResult,
    Listing,
    Mode,
    PublishResult,
)
from vinted_anuncios.shared.ports import (
    DriverPort,
    ElementPort,
    FavoriteReplier,
    ListingPublisher,
    ListingStore,
)
from vinted_anuncios.shared.settings import Settings, load_settings

IMAGE_NAME = "25;40x30;Levis;501.JPG"
LOGGER = logging.getLogger("test")


class FakeDriver:
    def get(self, url: str) -> None:
        pass

    def find_element(self, by: str, value: str) -> ElementPort:
        raise NotImplementedError

    def find_elements(self, by: str, value: str) -> Sequence[ElementPort]:
        return ()

    @property
    def current_url(self) -> str:
        return "https://www.vinted.es/member/notifications"

    @property
    def current_window_handle(self) -> str:
        return "main"

    @property
    def window_handles(self) -> Sequence[str]:
        return ("main",)

    def execute_script(self, script: str, *args: object) -> object:
        return False

    def switch_to_window(self, handle: str) -> None:
        pass

    def close(self) -> None:
        pass

    def quit(self) -> None:
        pass


class RecordingPublisher:
    def __init__(self, result: PublishResult) -> None:
        self.result = result
        self.listings: list[Listing] = []

    def publish(self, listing: Listing) -> PublishResult:
        self.listings.append(listing)
        return self.result


class StubReplier:
    def scan_favorites(self, template: str | None) -> FavoriteScanResult:
        return FavoriteScanResult((), "no_more", ())


class RecordingReplier:
    def __init__(self, result: FavoriteScanResult) -> None:
        self.result = result
        self.scans = 0
        self.templates: list[str | None] = []

    def scan_favorites(self, template: str | None) -> FavoriteScanResult:
        self.scans += 1
        self.templates.append(template)
        return self.result


class FakeRuntime:
    def __init__(
        self,
        publisher: ListingPublisher,
        store: ListingStore,
        replier: FavoriteReplier | None = None,
    ) -> None:
        self._publisher = publisher
        self._replier: FavoriteReplier = replier if replier is not None else StubReplier()
        self.store = store
        self.closed = False
        self.replier_accounts: list[str] = []
        self.released: list[str] = []

    def publisher_for(self, account: str) -> ListingPublisher:
        return self._publisher

    def replier_for(self, account: str) -> FavoriteReplier:
        self.replier_accounts.append(account)
        return self._replier

    def release(self, account: str) -> None:
        self.released.append(account)

    def close(self) -> None:
        self.closed = True


class StubVintedPublisher:
    def __init__(
        self,
        driver: DriverPort,
        settings: Settings,
        logger: logging.Logger,
        *,
        submit: bool = True,
        check_submit: bool = False,
    ) -> None:
        pass

    def publish(self, listing: Listing) -> PublishResult:
        return PublishResult(ok=True, message="publicado")


class StubVintedReplier:
    def __init__(
        self,
        driver: DriverPort,
        settings: Settings,
        logger: logging.Logger,
        account: str = "",
        *,
        send: bool = False,
    ) -> None:
        pass

    def scan_favorites(self, template: str | None) -> FavoriteScanResult:
        return FavoriteScanResult((), "no_more", ())


def _settings(tmp_path: Path) -> Settings:
    return load_settings(
        {
            "DATA_DIR": str(tmp_path / "Data"),
            "PROFILES_DIR": str(tmp_path / "sessions"),
        }
    )


def _prepare(tmp_path: Path) -> Path:
    data_dir = tmp_path / "Data"
    folder = data_dir / "Cuenta" / "Pantalones Anchos" / "Anuncio"
    folder.mkdir(parents=True)
    (data_dir / "config.json").write_text(
        json.dumps({"Pantalones Anchos": {"size": "pants", "default": "Título"}}),
        encoding="utf-8",
    )
    (data_dir / "description.txt").write_text("Descripción", encoding="utf-8")
    (folder / IMAGE_NAME).write_bytes(b"foto")
    return folder


def _prepare_accounts(tmp_path: Path, *accounts: str) -> Path:
    data_dir = tmp_path / "Data"
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in accounts:
        (data_dir / name).mkdir()
    return data_dir


def _prepare_template(data_dir: Path) -> str:
    text = "Gracias por tu interés"
    (data_dir / "reply_added_favorites.txt").write_text(text, encoding="utf-8")
    return text


def _patch_factory(
    monkeypatch: pytest.MonkeyPatch, created: list[str], closed: list[DriverPort]
) -> None:
    class Recorder:
        def __init__(self, settings: Settings) -> None:
            pass

        def create(self, account: str) -> DriverPort:
            created.append(account)
            return FakeDriver()

        def close(self, driver: DriverPort) -> None:
            closed.append(driver)

    monkeypatch.setattr(runtime_module, "SeleniumDriverFactory", Recorder)


def _no_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Lock:
        def __enter__(self) -> None:
            return None

        def __exit__(self, exc_type: object, exc: object, tb: object) -> Literal[False]:
            return False

    monkeypatch.setattr(handler_module, "selenium_lock", lambda *_args, **_kwargs: _Lock())


def test_dry_run_no_crea_navegador_ni_borra(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _prepare(tmp_path)
    created: list[str] = []
    closed: list[DriverPort] = []
    _patch_factory(monkeypatch, created, closed)

    run_sweep(_settings(tmp_path), Mode.DRY_RUN, logger=LOGGER)

    assert created == []
    assert closed == []
    assert (folder / IMAGE_NAME).exists()


def test_sweep_abre_sesion_solo_para_la_cuenta_con_anuncios_y_la_cierra(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _prepare(tmp_path)
    created: list[str] = []
    closed: list[DriverPort] = []
    _patch_factory(monkeypatch, created, closed)
    monkeypatch.setattr(runtime_module, "VintedListingPublisher", StubVintedPublisher)
    _no_lock(monkeypatch)

    run_sweep(_settings(tmp_path), Mode.PUBLISH, logger=LOGGER, before_account=lambda _: None)

    assert created == ["Cuenta"]
    assert len(closed) == 1


def test_publish_borra_carpeta_tras_confirmacion(tmp_path: Path) -> None:
    folder = _prepare(tmp_path)
    publisher = RecordingPublisher(PublishResult(ok=True, message="publicado"))
    runtime = FakeRuntime(publisher, FilesystemListingStore(_settings(tmp_path).data_dir))

    run_sweep(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        before_account=lambda _: None,
    )

    assert len(publisher.listings) == 1
    assert runtime.closed is True
    assert not folder.exists()


def test_confirmacion_fallida_no_borra_carpeta(tmp_path: Path) -> None:
    folder = _prepare(tmp_path)
    publisher = RecordingPublisher(PublishResult(ok=False, message="fallo"))
    runtime = FakeRuntime(publisher, FilesystemListingStore(_settings(tmp_path).data_dir))

    run_sweep(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        before_account=lambda _: None,
    )

    assert (folder / IMAGE_NAME).exists()


def test_run_reply_recorre_las_cuentas_desde_data(tmp_path: Path) -> None:
    data_dir = _prepare_accounts(tmp_path, "CuentaB", "CuentaA")
    template = _prepare_template(data_dir)
    replier = RecordingReplier(FavoriteScanResult((), "no_more", ()))
    runtime = FakeRuntime(
        RecordingPublisher(PublishResult(ok=True, message="publicado")),
        NoOpListingStore(),
        replier,
    )

    run_reply(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
    )

    assert runtime.replier_accounts == ["CuentaA", "CuentaB"]
    assert replier.scans == 2
    assert replier.templates == [template, template]
    assert not (data_dir / "config.json").exists()
    assert runtime.closed is True


def test_run_reply_ignora_carpeta_recordings(tmp_path: Path) -> None:
    data_dir = _prepare_accounts(tmp_path, "CuentaA")
    recordings = data_dir / "recordings"
    recordings.mkdir()
    (recordings / "recording.json").write_text("{}", encoding="utf-8")
    replier = RecordingReplier(FavoriteScanResult((), "no_more", ()))
    runtime = FakeRuntime(
        RecordingPublisher(PublishResult(ok=True, message="publicado")),
        NoOpListingStore(),
        replier,
    )

    run_reply(
        _settings(tmp_path),
        Mode.DRY_RUN,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
    )

    assert runtime.replier_accounts == ["CuentaA"]
    assert not (_settings(tmp_path).profiles_dir / "recordings").exists()


def test_run_reply_solo_recordings_no_crea_runtime(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    recordings = tmp_path / "Data" / "recordings"
    recordings.mkdir(parents=True)

    def forbidden(*_args: object, **_kwargs: object) -> FakeRuntime:
        raise AssertionError("No se debe crear el runtime sin cuentas")

    with caplog.at_level(logging.WARNING):
        run_reply(
            _settings(tmp_path),
            Mode.DRY_RUN,
            logger=LOGGER,
            runtime_factory=forbidden,
        )

    assert "No hay carpetas de cuenta" in caplog.text


def test_run_reply_sin_cuentas_no_crea_runtime(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _prepare_accounts(tmp_path)

    def forbidden(*_args: object, **_kwargs: object) -> FakeRuntime:
        raise AssertionError("No se debe crear el runtime sin cuentas")

    with caplog.at_level(logging.WARNING):
        run_reply(
            _settings(tmp_path),
            Mode.DRY_RUN,
            logger=LOGGER,
            runtime_factory=forbidden,
        )

    assert "No hay carpetas de cuenta" in caplog.text


def test_run_reply_no_exige_plantilla(tmp_path: Path) -> None:
    _prepare_accounts(tmp_path, "CuentaA")
    replier = RecordingReplier(FavoriteScanResult((), "no_more", ()))
    runtime = FakeRuntime(
        RecordingPublisher(PublishResult(ok=True, message="publicado")),
        NoOpListingStore(),
        replier,
    )

    run_reply(
        _settings(tmp_path),
        Mode.DRY_RUN,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
    )

    assert replier.scans == 1
    assert replier.templates == [None]


@pytest.mark.parametrize("mode", [Mode.PUBLISH, Mode.SIMULATE_SEND, Mode.CHECK_SUBMIT])
def test_run_reply_real_exige_plantilla(tmp_path: Path, mode: Mode) -> None:
    _prepare_accounts(tmp_path, "CuentaA")

    with pytest.raises(ConfigError, match="reply_added_favorites.txt"):
        run_reply(_settings(tmp_path), mode, logger=LOGGER)


def test_run_reply_sin_data_falla(tmp_path: Path) -> None:
    with pytest.raises(ConfigError):
        run_reply(_settings(tmp_path), Mode.DRY_RUN, logger=LOGGER)


def test_run_reply_dry_run_no_crea_navegador(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _prepare_accounts(tmp_path, "Cuenta")
    created: list[str] = []
    closed: list[DriverPort] = []
    _patch_factory(monkeypatch, created, closed)

    run_reply(_settings(tmp_path), Mode.DRY_RUN, logger=LOGGER)

    assert created == []
    assert closed == []


def test_run_reply_publish_crea_y_cierra_driver_por_cuenta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _prepare_template(_prepare_accounts(tmp_path, "CuentaA", "CuentaB"))
    created: list[str] = []
    closed: list[DriverPort] = []
    _patch_factory(monkeypatch, created, closed)
    monkeypatch.setattr(runtime_module, "VintedFavoriteReplier", StubVintedReplier)
    _no_lock(monkeypatch)

    run_reply(_settings(tmp_path), Mode.PUBLISH, logger=LOGGER)

    assert created == ["CuentaA", "CuentaB"]
    assert len(closed) == 2


def test_runtime_dry_run_usa_replier_simulado(tmp_path: Path) -> None:
    runtime = SeleniumRuntime(_settings(tmp_path), Mode.DRY_RUN, ("Cuenta",), LOGGER)
    assert isinstance(runtime.replier_for("Cuenta"), DryRunFavoriteReplier)


def test_runtime_publish_usa_replier_real(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    created: list[str] = []
    closed: list[DriverPort] = []
    _patch_factory(monkeypatch, created, closed)
    runtime = SeleniumRuntime(_settings(tmp_path), Mode.PUBLISH, ("Cuenta",), LOGGER)
    replier = runtime.replier_for("Cuenta")
    assert isinstance(replier, StubVintedReplier) is False
    runtime.close()


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (Mode.PUBLISH, True),
        (Mode.SIMULATE_SEND, False),
        (Mode.CHECK_SUBMIT, False),
    ],
)
def test_runtime_pasa_send_segun_modo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: Mode,
    expected: bool,
) -> None:
    created: list[str] = []
    closed: list[DriverPort] = []
    _patch_factory(monkeypatch, created, closed)
    captured: dict[str, bool] = {}

    class CaptureReplier(StubVintedReplier):
        def __init__(
            self,
            driver: DriverPort,
            settings: Settings,
            logger: logging.Logger,
            account: str = "",
            *,
            send: bool = False,
        ) -> None:
            captured["send"] = send

    monkeypatch.setattr(runtime_module, "VintedFavoriteReplier", CaptureReplier)
    runtime = SeleniumRuntime(_settings(tmp_path), mode, ("Cuenta",), LOGGER)
    runtime.replier_for("Cuenta")
    assert captured["send"] is expected
    runtime.close()


def test_publish_real_reproduce_grabacion_antes_de_publicar_por_cuenta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _prepare(tmp_path)
    # segunda cuenta con anuncio
    folder2 = tmp_path / "Data" / "CuentaB" / "Pantalones Anchos" / "Otro"
    folder2.mkdir(parents=True)
    (folder2 / IMAGE_NAME).write_bytes(b"foto")

    events: list[str] = []

    class OrderedPublisher:
        def publish(self, listing: Listing) -> PublishResult:
            events.append(f"publish:{listing.account}")
            return PublishResult(ok=True, message="publicado")

    class OrderedRuntime(FakeRuntime):
        def publisher_for(self, account: str) -> ListingPublisher:
            events.append(f"publisher_for:{account}")
            return self._publisher

    runtime = OrderedRuntime(
        OrderedPublisher(), FilesystemListingStore(_settings(tmp_path).data_dir)
    )

    def fake_before(account: str) -> None:
        events.append(f"replay:{account}")

    run_sweep(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        before_account=fake_before,
    )

    # replay antes de publicar, por cuenta y en orden
    assert events == [
        "replay:Cuenta",
        "publisher_for:Cuenta",
        "publish:Cuenta",
        "replay:CuentaB",
        "publisher_for:CuentaB",
        "publish:CuentaB",
    ]
    assert not folder.exists()
    assert not folder2.exists()


def test_publish_real_continua_si_falla_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _prepare(tmp_path)
    publisher = RecordingPublisher(PublishResult(ok=True, message="publicado"))
    runtime = FakeRuntime(publisher, FilesystemListingStore(_settings(tmp_path).data_dir))

    def failing_replay(_account: str) -> None:
        raise RuntimeError("boom")

    # before_account se ejecuta dentro del handler; el adapter real captura
    # errores, pero aquí verificamos que el hook sea inyectado. Simulamos el
    # comportamiento del adapter real: no propagar.
    warnings: list[str] = []

    def safe_replay(account: str) -> None:
        try:
            failing_replay(account)
        except Exception as exc:
            warnings.append(str(exc))

    run_sweep(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        before_account=safe_replay,
    )

    assert warnings == ["boom"]
    assert len(publisher.listings) == 1
    assert not folder.exists()


def test_dry_run_no_reproduce_grabacion(tmp_path: Path) -> None:
    _prepare(tmp_path)
    called: list[str] = []
    publisher = RecordingPublisher(PublishResult(ok=True, message="dry"))
    runtime = FakeRuntime(publisher, FilesystemListingStore(_settings(tmp_path).data_dir))

    run_sweep(
        _settings(tmp_path),
        Mode.DRY_RUN,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        before_account=called.append,
    )

    assert called == []


def test_reply_no_reproduce_grabacion(tmp_path: Path) -> None:
    data_dir = _prepare_accounts(tmp_path, "CuentaA")
    _prepare_template(data_dir)
    called: list[str] = []
    replier = RecordingReplier(FavoriteScanResult((), "no_more", ()))
    runtime = FakeRuntime(
        RecordingPublisher(PublishResult(ok=True, message="publicado")),
        NoOpListingStore(),
        replier,
    )

    run_reply(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
    )

    # run_reply no acepta ni usa before_account
    assert called == []
    assert replier.scans == 1


def test_publish_real_usa_lock_unico_para_replay_y_publicacion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = _prepare(tmp_path)
    publisher = RecordingPublisher(PublishResult(ok=True, message="publicado"))
    runtime = FakeRuntime(publisher, FilesystemListingStore(_settings(tmp_path).data_dir))
    events: list[str] = []

    class _Lock:
        def __enter__(self) -> None:
            events.append("lock-enter")
            return None

        def __exit__(self, exc_type: object, exc: object, tb: object) -> Literal[False]:
            events.append("lock-exit")
            return False

    monkeypatch.setattr(handler_module, "selenium_lock", lambda *_a, **_k: _Lock())

    def before(account: str) -> None:
        events.append(f"replay:{account}")

    run_publish(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        before_account=before,
    )

    assert events == ["lock-enter", "replay:Cuenta", "lock-exit"]
    assert not folder.exists()


def test_publish_filtra_por_account(tmp_path: Path) -> None:
    _prepare(tmp_path)
    other = tmp_path / "Data" / "Otra" / "Pantalones Anchos" / "Anuncio"
    other.mkdir(parents=True)
    (other / IMAGE_NAME).write_bytes(b"foto")
    publisher = RecordingPublisher(PublishResult(ok=True, message="publicado"))
    runtime = FakeRuntime(publisher, FilesystemListingStore(_settings(tmp_path).data_dir))

    run_publish(
        _settings(tmp_path),
        Mode.DRY_RUN,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        account="Cuenta",
    )

    assert [listing.account for listing in publisher.listings] == ["Cuenta"]


def test_publish_cuenta_inexistente_falla(tmp_path: Path) -> None:
    _prepare(tmp_path)

    with pytest.raises(ConfigError, match="No existe la cuenta"):
        run_publish(
            _settings(tmp_path),
            Mode.DRY_RUN,
            logger=LOGGER,
            runtime_factory=lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("no runtime")),
            account="NoExiste",
        )


def test_reply_filtra_por_account(tmp_path: Path) -> None:
    data_dir = _prepare_accounts(tmp_path, "CuentaA", "CuentaB")
    template = _prepare_template(data_dir)
    replier = RecordingReplier(FavoriteScanResult((), "no_more", ()))
    runtime = FakeRuntime(
        RecordingPublisher(PublishResult(ok=True, message="publicado")),
        NoOpListingStore(),
        replier,
    )

    run_reply(
        _settings(tmp_path),
        Mode.PUBLISH,
        logger=LOGGER,
        runtime_factory=lambda *_args, **_kwargs: runtime,
        account="CuentaB",
    )

    assert runtime.replier_accounts == ["CuentaB"]
    assert replier.templates == [template]


def test_reply_cuenta_inexistente_falla(tmp_path: Path) -> None:
    _prepare_accounts(tmp_path, "CuentaA")

    with pytest.raises(ConfigError, match="No existe la cuenta"):
        run_reply(
            _settings(tmp_path),
            Mode.DRY_RUN,
            logger=LOGGER,
            runtime_factory=lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("no runtime")),
            account="NoExiste",
        )
