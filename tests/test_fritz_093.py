"""0.9.3: FRITZ!Box-Zusammenfassung auf der Kachel, Zustände auf Deutsch, Kachel ohne Werte öffnet ihr Fenster,
Übernahme einer alten FRITZ!Box-Kachel (nur Vorlagentext + Popup) mit Rufnummern, Heizungen und Fenster."""
from custom_components.homelines.windows import clean_layout

from test_card_windows_090 import CARD_SR, _open

FRITZ_ENTS = ["sensor.fritz_box_rufnummer_1_status", "sensor.fritz_box_rufnummer_2_status", "sensor.heizung_kueche_batterie"]


def _tile(combine="fritz", ents=None, rid="t-fritz"):
    return {"id": rid, "kind": "tile", "on": True, "name": "FRITZ!Box", "icon": "mdi:phone-classic",
            "entities": FRITZ_ENTS if ents is None else ents, "combine": combine, "rules": [], "second": "none"}


def test_clean_layout_keeps_fritz():
    lay = clean_layout({"rows": [_tile()]})
    assert lay["rows"][0]["combine"] == "fritz"


async def _tile_state(page):
    return await page.evaluate(f"""() => {{ const t = {CARD_SR}.querySelector('homelines-tile');
      return {{ text: t.shadowRoot.querySelector('.s').textContent, cls: t.shadowRoot.querySelector('ha-card').className }}; }}""")


async def test_fritz_summary_on_tile(hass, unifi, ping):
    p, browser, page, errors = await _open(hass, unifi, ping, layout={"rows": [_tile()]})
    try:
        await page.evaluate("document.body.innerHTML=''; add('homelines-card', {})")
        await page.wait_for_function(f"{CARD_SR}.querySelector('homelines-tile')")
        await page.wait_for_timeout(100)
        # eine Rufnummer nicht registriert → rot, Batterie 15 % wird genannt
        r = await _tile_state(page)
        assert r["text"] == "1/2 Rufnummern · Heizung Küche: 15 %" and "err" in r["cls"]
        # alles in Ordnung
        await page.evaluate("""() => { HASS.states['sensor.fritz_box_rufnummer_2_status'] = { state: 'registered', attributes: { friendly_name: 'Rufnummer 2' } };
          HASS.states['sensor.heizung_kueche_batterie'] = { ...HASS.states['sensor.heizung_kueche_batterie'], state: '80' };
          document.body.innerHTML=''; add('homelines-card', {}); }""")
        await page.wait_for_function(f"{CARD_SR}.querySelector('homelines-tile')")
        await page.wait_for_timeout(100)
        r = await _tile_state(page)
        assert r["text"] == "2/2 Rufnummern · Heizung ok" and "err" not in r["cls"] and "warn" not in r["cls"]
        # Batterie nicht erreichbar → gelb
        await page.evaluate("""() => { HASS.states['sensor.heizung_kueche_batterie'] = { ...HASS.states['sensor.heizung_kueche_batterie'], state: 'unavailable' };
          document.body.innerHTML=''; add('homelines-card', {}); }""")
        await page.wait_for_function(f"{CARD_SR}.querySelector('homelines-tile')")
        await page.wait_for_timeout(100)
        r = await _tile_state(page)
        assert r["text"] == "2/2 Rufnummern · Heizung Küche: nicht erreichbar" and "warn" in r["cls"]
        assert not errors, errors
    finally:
        await browser.close(); await p.stop()


async def test_states_in_german(hass, unifi, ping):
    p, browser, page, errors = await _open(hass, unifi, ping, layout={"rows": [_tile("list", FRITZ_ENTS[:2])]})
    try:
        await page.evaluate("document.body.innerHTML=''; add('homelines-card', {})")
        await page.wait_for_function(f"{CARD_SR}.querySelector('homelines-tile')")
        await page.wait_for_timeout(100)
        r = await _tile_state(page)
        assert r["text"] == "registriert · nicht registriert"
        # Fenster der Kachel: Liste mit deutschen Zuständen
        await page.evaluate(f"{CARD_SR}.querySelector('homelines-tile').shadowRoot.querySelector('ha-card').click()")
        await page.wait_for_selector("homelines-detail .hld")
        txt = await page.evaluate("document.querySelector('homelines-detail').textContent")
        assert "registriert" in txt and "registered" not in txt
        assert not errors, errors
    finally:
        await browser.close(); await p.stop()


async def test_tile_without_entities_opens_window(hass, unifi, ping):
    p, browser, page, errors = await _open(hass, unifi, ping, layout={"rows": [_tile("list", [])]})
    try:
        await page.evaluate("document.body.innerHTML=''; add('homelines-card', {})")
        await page.wait_for_function(f"{CARD_SR}.querySelector('homelines-tile')")
        await page.evaluate(f"{CARD_SR}.querySelector('homelines-tile').shadowRoot.querySelector('ha-card').click()")
        await page.wait_for_selector("homelines-detail .hld")
        assert not errors, errors
    finally:
        await browser.close(); await p.stop()


async def test_old_fritz_tile_is_filled_on_first_edit(hass, unifi, ping):
    p, browser, page, errors = await _open(hass, unifi, ping)
    try:
        await page.evaluate("""() => { document.body.innerHTML = ''; add('homelines-card', { tiles: [
          { name: 'FRITZ!Box', icon: 'mdi:phone-classic', navigation_path: '#fritzbox', text: '{{ 4 }}/4 Rufnummern' },
          { name: 'Notiz', icon: 'mdi:note', text: 'nur Text' }] }); }""")
        await page.wait_for_function(f"{CARD_SR}.querySelector('.hlpen')")
        await page.evaluate(f"{CARD_SR}.querySelector('.hlpen').click()")
        await page.evaluate(f"{CARD_SR}.querySelector('[data-ce=save]').click()")
        await page.wait_for_function("SENT.filter(m => m.type === 'homelines/set_layout').length === 1")
        sent = await page.evaluate("SENT")
        rows = [m for m in sent if m["type"] == "homelines/set_layout"][0]["layout"]["rows"]
        fritz = [r for r in rows if r.get("name") == "FRITZ!Box"][0]
        note = [r for r in rows if r.get("name") == "Notiz"][0]
        assert fritz["combine"] == "fritz" and set(FRITZ_ENTS) <= set(fritz["entities"])
        assert note["entities"] == []
        win = [m for m in sent if m["type"] == "homelines/set_windows"]
        assert [w["key"] for w in win] == [fritz["id"]]
        assert [b["title"] for b in win[0]["blocks"]][:2] == ["Telefonie", "Heizung (DECT)"]
        assert not errors, errors
    finally:
        await browser.close(); await p.stop()
