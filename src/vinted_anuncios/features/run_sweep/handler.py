from __future__ import annotations

import logging
from collections.abc import Callable

from ...adapters.recording_player import RecordingPlayer
from ...shared.config import (
    ConfigError,
    load_config,
    load_reply_template,
    validate_data_dir,
    validate_reply_data_dir,
)
from ...shared.models import Mode, ScanResult
from ...shared.ports import Runtime
from ...shared.selenium_lock import selenium_lock
from ...shared.settings import Settings
from ..publish_listings import handler as publish_handler
from ..publish_listings.command import PublishListings
from ..reply_favorites import handler as reply_handler
from ..reply_favorites.command import ScanFavoriteNotifications
from ..scan_listings import handler as scan_handler
from ..scan_listings.query import ScanListings, account_directories
from .runtime import SeleniumRuntime

RuntimeFactory = Callable[..., Runtime]
BeforeAccount = Callable[[str], None]


def _accounts(settings: Settings) -> tuple[str, ...]:
    return tuple(item.name for item in account_directories(settings.data_dir))


def _selected_accounts(settings: Settings, account: str | None) -> tuple[str, ...]:
    accounts = _accounts(settings)
    if account is None:
        return accounts
    if account not in accounts:
        raise ConfigError(f"No existe la cuenta {account!r} en {settings.data_dir}")
    return (account,)


def _publish(
    runtime: Runtime,
    result: ScanResult,
    settings: Settings,
    logger: logging.Logger,
    *,
    before_account: BeforeAccount | None = None,
) -> None:
    publish_handler.handle(
        PublishListings(listings=result.listings),
        publisher_for=runtime.publisher_for,
        store=runtime.store,
        release=runtime.release,
        logger=logger,
        pause_seconds=settings.pause_between_listings,
        before_account=before_account,
    )


def _reply(
    runtime: Runtime,
    accounts: tuple[str, ...],
    template: str | None,
    settings: Settings,
    logger: logging.Logger,
) -> None:
    result = reply_handler.handle(
        ScanFavoriteNotifications(accounts=accounts, template=template),
        replier_for=runtime.replier_for,
        logger=logger,
        pause_seconds=settings.pause_between_accounts,
        release=runtime.release,
    )
    logger.info(
        "Respuesta de favoritos completada: %s notificaciones, motivo=%s, errores=%s",
        len(result.notifications),
        result.stopped_reason,
        len(result.errors),
    )


def run_publish(
    settings: Settings,
    mode: Mode,
    *,
    logger: logging.Logger,
    runtime_factory: RuntimeFactory = SeleniumRuntime,
    before_account: BeforeAccount | None = None,
    account: str | None = None,
) -> None:
    """Escanea ``Data`` y publica anuncios; no revisa favoritos."""
    validate_data_dir(settings.data_dir)
    config = load_config(settings.data_dir)
    result = scan_handler.handle(
        ScanListings(data_dir=settings.data_dir, config=config, account=account)
    )
    for error in result.errors:
        logger.error("Error de escaneo: %s", error)

    accounts = _selected_accounts(settings, account)
    if mode is Mode.DRY_RUN:
        runtime = runtime_factory(settings, mode, accounts, logger)
        try:
            _publish(runtime, result, settings, logger)
        finally:
            runtime.close()
        return

    replay = before_account
    if replay is None:
        replay = RecordingPlayer(settings, logger).play_for_account

    # Lock único para todo el barrido real (replay + publicación), como antes.
    with selenium_lock(settings, logger):
        runtime = runtime_factory(settings, mode, accounts, logger)
        try:
            _publish(runtime, result, settings, logger, before_account=replay)
        finally:
            runtime.close()


def run_reply(
    settings: Settings,
    mode: Mode,
    *,
    logger: logging.Logger,
    runtime_factory: RuntimeFactory = SeleniumRuntime,
    account: str | None = None,
) -> None:
    """Responde favoritos pendientes en cada cuenta; no publica anuncios."""
    validate_reply_data_dir(settings.data_dir)
    accounts = _selected_accounts(settings, account)
    if not accounts:
        logger.warning(
            "No hay carpetas de cuenta en %s; no se responden favoritos", settings.data_dir
        )
        return

    template = None if mode is Mode.DRY_RUN else load_reply_template(settings.data_dir)

    if mode is Mode.DRY_RUN:
        runtime = runtime_factory(settings, mode, accounts, logger)
        try:
            _reply(runtime, accounts, template, settings, logger)
        finally:
            runtime.close()
        return

    with selenium_lock(settings, logger):
        runtime = runtime_factory(settings, mode, accounts, logger)
        try:
            _reply(runtime, accounts, template, settings, logger)
        finally:
            runtime.close()


def run_sweep(
    settings: Settings,
    mode: Mode,
    *,
    logger: logging.Logger,
    runtime_factory: RuntimeFactory = SeleniumRuntime,
    before_account: BeforeAccount | None = None,
    account: str | None = None,
) -> None:
    """Alias de ``run_publish``: escanea ``Data`` y publica; no revisa favoritos."""
    run_publish(
        settings,
        mode,
        logger=logger,
        runtime_factory=runtime_factory,
        before_account=before_account,
        account=account,
    )
