from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.keys import Keys

from vinted_anuncios.adapters import selectors
from vinted_anuncios.adapters import vinted_replier as replier_module
from vinted_anuncios.adapters.vinted_replier import VintedFavoriteReplier
from vinted_anuncios.shared.ports import DriverPort, ElementPort
from vinted_anuncios.shared.settings import Settings, load_settings

LOGGER = logging.getLogger("test")
TEMPLATE = "Gracias por tu interés"


@dataclass
class Calls:
    fills: list[tuple[str, str]] = field(default_factory=list)
    clicks: list[str] = field(default_factory=list)
    sends: list[tuple[str, str]] = field(default_factory=list)
    opened: list[str] = field(default_factory=list)
    closed: list[str] = field(default_factory=list)
    scrolls: list[float] = field(default_factory=list)


class FakeElement:
    def __init__(self, text: str = "", attributes: dict[str, str] | None = None) -> None:
        self.text = text
        self._attributes = attributes or {}

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, value: str) -> None:
        self._text = value

    def clear(self) -> None:
        pass

    def send_keys(self, *value: str) -> None:
        pass

    def click(self) -> None:
        pass

    def get_attribute(self, name: str) -> str | None:
        return self._attributes.get(name)

    def find_element(self, by: str, value: str) -> ElementPort:
        return FakeElement()


class FakeDriver:
    def __init__(self, wrappers: Sequence[ElementPort]) -> None:
        self._wrappers = wrappers
        self.urls: list[str] = []
        self.current_window_handle = "main"
        self.window_handles = ("main",)

    def get(self, url: str) -> None:
        self.urls.append(url)

    def find_element(self, by: str, value: str) -> ElementPort:
        return FakeElement()

    def find_elements(self, by: str, value: str) -> Sequence[ElementPort]:
        return self._wrappers

    @property
    def current_url(self) -> str:
        return "https://www.vinted.es/member/notifications"

    def execute_script(self, script: str, *args: object) -> object:
        return False

    def switch_to_window(self, handle: str) -> None:
        self.current_window_handle = handle

    def close(self) -> None:
        pass

    def quit(self) -> None:
        pass


def _settings() -> Settings:
    return load_settings(
        {
            "DATA_DIR": "Data",
            "SELENIUM_ACTION_DELAY_MIN": "0",
            "SELENIUM_ACTION_DELAY_MAX": "0",
        }
    )


def _wrapper(notification_id: str) -> FakeElement:
    return FakeElement(
        text="Ha añadido el artículo a sus favoritos",
        attributes={
            "data-notification-id": notification_id,
            "href": f"https://www.vinted.es/messages/{notification_id}",
        },
    )


def _current_id(calls: Calls) -> str:
    if not calls.opened:
        return ""
    return calls.opened[-1].rsplit("/", 1)[-1]


def _build(
    monkeypatch: pytest.MonkeyPatch,
    wrappers: Sequence[ElementPort],
    *,
    send: bool,
    placeholders: Sequence[str] | None = None,
    replied_ids: Sequence[str] = (),
    message_ids: Sequence[str] = (),
    fail_modal_ids: Sequence[str] = (),
    fail_message_ids: Sequence[str] = (),
    fail_close_ids: Sequence[str] = (),
    scroll_moves: bool = False,
) -> tuple[VintedFavoriteReplier, FakeDriver, Calls]:
    driver = FakeDriver(wrappers)
    calls = Calls()
    prices = list(placeholders or ["24,95 €"] * len(wrappers))
    replied = frozenset(replied_ids)
    messages = frozenset(message_ids)
    fail_modal = frozenset(fail_modal_ids)
    fail_messages = frozenset(fail_message_ids)
    fail_close = frozenset(fail_close_ids)
    failed_messages: set[str] = set()

    class NoPacer:
        def pause(self) -> None:
            pass

    monkeypatch.setattr(replier_module, "ActionPacer", lambda *_args: NoPacer())
    monkeypatch.setattr(replier_module, "wait_for_page_ready", lambda *_args: None)

    def fake_wait_for_all(*_args: object) -> Sequence[ElementPort]:
        return wrappers

    def fake_scroll(_driver: DriverPort, amount: float = 900) -> bool:
        calls.scrolls.append(amount)
        return scroll_moves

    def fake_open_tab(_driver: DriverPort, url: str) -> str:
        calls.opened.append(url)
        return "tab"

    def fake_close(_driver: DriverPort, main_handle: str) -> None:
        current = _current_id(calls)
        if current in fail_close:
            raise WebDriverException("fallo al cerrar la pestaña")
        calls.closed.append(main_handle)

    def fake_wait_for(_driver: DriverPort, css: str, _timeout: float) -> ElementPort:
        current = _current_id(calls)
        if css == selectors.SELECTOR_CONVERSATION_MESSAGES:
            if current in messages:
                return FakeElement()
            raise TimeoutException("sin mensajes en la conversación")
        if css == selectors.SELECTOR_REPLIED_MARKER:
            if current in replied:
                return FakeElement()
            raise TimeoutException("sin marcador de respondida")
        if css == selectors.SELECTOR_OFFER_PRICE_INPUT:
            # La modal se espera antes de comprobar si está respondida y después
            # al leer el precio: mismo placeholder para la misma conversación.
            index = max(len(calls.opened) - 1, 0)
            return FakeElement(attributes={"placeholder": prices[index]})
        raise AssertionError(f"Selector inesperado: {css}")

    def fake_fill(_driver: DriverPort, css: str, value: str, _timeout: float) -> None:
        calls.fills.append((css, value))

    def fake_click(_driver: DriverPort, css: str, _timeout: float) -> None:
        current = _current_id(calls)
        if css == selectors.SELECTOR_MAKE_OFFER_BUTTON and current in fail_modal:
            raise TimeoutException("la modal de oferta no apareció")
        calls.clicks.append(css)

    def fake_send_keys(_driver: DriverPort, css: str, value: str, _timeout: float) -> None:
        current = _current_id(calls)
        calls.sends.append((css, value))
        if value == TEMPLATE and current in fail_messages and current not in failed_messages:
            failed_messages.add(current)
            raise WebDriverException("fallo al enviar el mensaje")

    monkeypatch.setattr(replier_module, "wait_for_all", fake_wait_for_all)
    monkeypatch.setattr(replier_module, "scroll_window", fake_scroll)
    monkeypatch.setattr(replier_module, "open_tab", fake_open_tab)
    monkeypatch.setattr(replier_module, "close_current_tab", fake_close)
    monkeypatch.setattr(replier_module, "wait_for", fake_wait_for)
    monkeypatch.setattr(replier_module, "fill", fake_fill)
    monkeypatch.setattr(replier_module, "click_css", fake_click)
    monkeypatch.setattr(replier_module, "send_keys_css", fake_send_keys)

    replier = VintedFavoriteReplier(driver, _settings(), LOGGER, account="Cuenta", send=send)
    return replier, driver, calls


def test_responde_favorito_pendiente_con_la_oferta_y_el_mensaje(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wrapper = _wrapper("n1")
    replier, driver, calls = _build(monkeypatch, [wrapper], send=True)

    result = replier.scan_favorites(TEMPLATE)

    notice = result.notifications[0]
    assert driver.urls == [selectors.MEMBER_NOTIFICATIONS_URL]
    assert notice.replied is False
    assert notice.previous_price == "24,95"
    assert notice.offered_price == "22,95"
    assert notice.message_sent is True
    assert calls.fills == [(selectors.SELECTOR_OFFER_PRICE_INPUT, "22,95")]
    assert calls.clicks == [
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_OFFER_SUBMIT,
    ]
    assert calls.sends == [
        (selectors.SELECTOR_COMPOSER_INPUT, TEMPLATE),
        (selectors.SELECTOR_COMPOSER_INPUT, Keys.ENTER),
    ]
    assert calls.opened == ["https://www.vinted.es/messages/n1"]
    assert calls.closed == ["main"]
    assert result.errors == ()


def test_modos_real_sin_publicar_no_escriben(monkeypatch: pytest.MonkeyPatch) -> None:
    replier, _driver, calls = _build(monkeypatch, [_wrapper("n1")], send=False)

    result = replier.scan_favorites(TEMPLATE)

    assert result.notifications[0].offered_price == "22,95"
    assert result.notifications[0].message_sent is False
    assert calls.fills == []
    # Se abre la modal para leer el precio, pero no se envía nada.
    assert calls.clicks == [selectors.SELECTOR_MAKE_OFFER_BUTTON]
    assert calls.sends == []


def test_una_respondida_suelta_no_detiene_el_barrido(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper("n1"), _wrapper("n2")],
        send=True,
        replied_ids=["n1"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert [notice.replied for notice in result.notifications] == [True, False]
    assert result.notifications[1].message_sent is True
    assert result.stopped_reason == "no_more"
    assert calls.opened == [
        "https://www.vinted.es/messages/n1",
        "https://www.vinted.es/messages/n2",
    ]
    assert calls.clicks == [
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_OFFER_SUBMIT,
    ]
    assert result.errors == ()


def test_dos_respondidas_consecutivas_detienen_el_barrido(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper("n1"), _wrapper("n2"), _wrapper("n3")],
        send=True,
        replied_ids=["n1", "n2"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert len(result.notifications) == 2
    assert [notice.replied for notice in result.notifications] == [True, True]
    assert result.stopped_reason == "replied_found"
    assert calls.opened == [
        "https://www.vinted.es/messages/n1",
        "https://www.vinted.es/messages/n2",
    ]
    # Se abre la modal para detectar estado; no se envía oferta ni mensaje.
    assert calls.clicks == [
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
    ]
    assert calls.sends == []


def test_patron_respondida_pendiente_se_repite_hasta_el_ultimo_par(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    wrappers = [_wrapper(f"n{index}") for index in range(1, 7)]
    replier, _driver, calls = _build(
        monkeypatch,
        wrappers,
        send=True,
        replied_ids=["n1", "n3", "n5", "n6"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert [notice.replied for notice in result.notifications] == [
        True,
        False,
        True,
        False,
        True,
        True,
    ]
    assert [notice.message_sent for notice in result.notifications] == [
        False,
        True,
        False,
        True,
        False,
        False,
    ]
    assert result.stopped_reason == "replied_found"
    assert len(calls.opened) == 6
    # Todas abren modal; solo las pendientes envían oferta.
    assert calls.clicks == [
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_OFFER_SUBMIT,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_OFFER_SUBMIT,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
    ]


def test_conversacion_con_mensajes_se_considera_respondida(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper("n1"), _wrapper("n2")],
        send=True,
        message_ids=["n1", "n2"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert len(result.notifications) == 2
    assert [notice.replied for notice in result.notifications] == [True, True]
    assert result.stopped_reason == "replied_found"
    # Se abre la modal para detectar estado; no se envía oferta ni mensaje.
    assert calls.clicks == [
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
    ]
    assert calls.sends == []


def test_error_de_modal_reinicia_la_cadena(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper(f"n{index}") for index in range(1, 6)],
        send=True,
        replied_ids=["n1", "n3", "n4"],
        fail_modal_ids=["n2"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert len(result.notifications) == 3
    assert result.stopped_reason == "replied_found"
    assert len(calls.opened) == 4
    assert len(result.errors) == 1
    assert "notificación n2" in result.errors[0]
    assert "modal de oferta no apareció" in result.errors[0]
    # n2 falla al pulsar "Hacer oferta"; n1/n3/n4 sí abren la modal.
    assert calls.clicks == [
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
    ]


def test_precio_invalido_reinicia_la_cadena(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper(f"n{index}") for index in range(1, 4)],
        send=True,
        placeholders=["24,95 €", "abc", "24,95 €"],
        replied_ids=["n1", "n3"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert result.stopped_reason == "no_more"
    assert len(calls.opened) == 3
    assert len(result.errors) == 1
    assert "notificación n2" in result.errors[0]


def test_error_al_cerrar_pestaña_no_reinicia_la_cadena(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper(f"n{index}") for index in range(1, 4)],
        send=True,
        replied_ids=["n1", "n2"],
        fail_close_ids=["n1"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert result.stopped_reason == "replied_found"
    assert len(calls.opened) == 2
    assert len(result.errors) == 1
    assert "cerrar pestaña n1" in result.errors[0]


def test_precio_invalido_se_omite_y_continua(monkeypatch: pytest.MonkeyPatch) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper("n1"), _wrapper("n2")],
        send=True,
        placeholders=["abc", "24,95 €"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert len(result.notifications) == 2
    assert result.notifications[0].offered_price is None
    assert result.notifications[0].message_sent is False
    assert result.notifications[1].message_sent is True
    assert len(result.errors) == 1
    assert "notificación n1" in result.errors[0]
    assert calls.fills == [(selectors.SELECTOR_OFFER_PRICE_INPUT, "22,95")]


def test_fallo_del_mensaje_no_detiene_la_siguiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(
        monkeypatch,
        [_wrapper("n1"), _wrapper("n2")],
        send=True,
        placeholders=["24,95 €", "24,95 €"],
        fail_message_ids=["n1"],
    )

    result = replier.scan_favorites(TEMPLATE)

    assert result.notifications[0].message_sent is False
    assert result.notifications[1].message_sent is True
    assert len(result.errors) == 1
    assert "fallo al responder" in result.errors[0]
    # make-offer + submit por cada conversación.
    assert calls.clicks == [
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_OFFER_SUBMIT,
        selectors.SELECTOR_MAKE_OFFER_BUTTON,
        selectors.SELECTOR_OFFER_SUBMIT,
    ]


def test_scroll_se_detiene_tras_tres_intentos_sin_novedades(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replier, _driver, calls = _build(monkeypatch, [_wrapper("n1")], send=False, scroll_moves=True)

    replier.scan_favorites(TEMPLATE)

    assert len(calls.scrolls) == 3
    assert all(
        replier_module.SCROLL_MIN_PX <= amount <= replier_module.SCROLL_MAX_PX
        for amount in calls.scrolls
    )
