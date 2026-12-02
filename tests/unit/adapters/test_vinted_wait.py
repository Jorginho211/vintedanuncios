from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from selenium.common.exceptions import (
    ElementClickInterceptedException,
    StaleElementReferenceException,
)
from selenium.webdriver.common.keys import Keys

from vinted_anuncios.adapters import vinted_wait
from vinted_anuncios.adapters.vinted_wait import (
    click_css_native,
    retry_on_stale,
    scroll_next_page,
)


def test_reintenta_si_el_nodo_esta_obsoleto() -> None:
    attempts: list[int] = []

    def action() -> str:
        attempts.append(1)
        if len(attempts) < 3:
            raise StaleElementReferenceException("obsoleto")
        return "ok"

    assert retry_on_stale(action) == "ok"
    assert len(attempts) == 3


def test_agota_los_intentos_y_propaga_el_error() -> None:
    def action() -> str:
        raise StaleElementReferenceException("obsoleto")

    with pytest.raises(StaleElementReferenceException):
        retry_on_stale(action, attempts=2)


def test_click_css_native_usa_el_clic_del_elemento(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element = MagicMock()
    monkeypatch.setattr(vinted_wait, "wait_for_clickable", lambda *_args, **_kwargs: element)
    driver = MagicMock()

    click_css_native(driver, "#disparador", 1)

    element.click.assert_called_once_with()
    driver.execute_script.assert_called_once()


def test_click_css_native_usa_enter_si_la_cabecera_obstruye_el_clic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    element = MagicMock()
    element.click.side_effect = ElementClickInterceptedException("tapado por la cabecera")
    monkeypatch.setattr(vinted_wait, "wait_for_clickable", lambda *_args, **_kwargs: element)

    click_css_native(MagicMock(), "#disparador", 1)

    element.send_keys.assert_called_once_with(Keys.ENTER)


def test_el_scroll_busca_el_ancestro_con_desplazamiento() -> None:
    driver = MagicMock()
    driver.execute_script.return_value = True

    assert scroll_next_page(driver, "[role='radio'][id^='brand-']") is True

    script, css = driver.execute_script.call_args.args
    assert "scrollHeight <= node.clientHeight" in script
    assert "node.scrollTop" in script
    assert css == "[role='radio'][id^='brand-']"


def test_el_scroll_informa_si_no_puede_avanzar() -> None:
    driver = MagicMock()
    driver.execute_script.return_value = False

    assert scroll_next_page(driver, "[role='radio']") is False
