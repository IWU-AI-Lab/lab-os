"""Issue #675: the voice of each assistant in ⚙, and its own voice in the live mode."""

from types import SimpleNamespace

import pytest

from lab_os import config, settings
from lab_os.ai.live import load_live
from lab_os.ai.local_voice import Kokoro
from lab_os.hub.live import LiveDesk
from lab_os.personas import current_persona


@pytest.fixture
def place(tmp_path):
    folder = config.new_place(tmp_path / "home")
    config.use(folder)
    yield folder
    config.use(None)


def test_jarvis_offers_men_and_the_lab_assistant_every_voice():
    jarvis = settings.find("place:assistant_voices.jarvis")
    plain = settings.find("place:assistant_voices.lab-assistant")
    assert set(jarvis.options()) == set(Kokoro.MEN) and jarvis.default == "bm_fable"
    assert set(plain.options()) == set(Kokoro.MEN | Kokoro.WOMEN) and plain.default == "af_nova"
    assert jarvis.titles()["bm_george"] == "George (British man)"


def test_the_choice_is_kept_and_the_brain_checks_it(place):
    settings.write("place:assistant_voices.jarvis", "bm_george")
    settings.write("place:assistant_voices.lab-assistant", "bm_lewis")
    assert current_persona("jarvis").speakers["kokoro"] == "bm_george"
    assert current_persona("jarvis").speakers["openai"] == "vesper"  # the others stay
    assert current_persona("lab-assistant").speakers["kokoro"] == "bm_lewis"
    with pytest.raises(settings.SettingError):
        settings.write("place:assistant_voices.jarvis", "bf_emma")
    settings.write_value("place", "assistant_voices.jarvis", "bf_emma")  # written by hand
    assert current_persona("jarvis").speakers["kokoro"] == "bm_fable"


def test_each_assistant_has_its_own_live_voice():
    def voices(persona_id):
        chat = SimpleNamespace(persona=lambda: current_persona(persona_id))
        desk = LiveDesk(None, chat)
        return {name: desk.with_voice(s).voice for name, s in load_live().items()}

    assert voices("jarvis") == {"gemini": "en-gb-assistant-2", "openai": "vesper"}
    assert voices("lab-assistant") == {"gemini": "en-gb-concierge-2", "openai": "willow"}
