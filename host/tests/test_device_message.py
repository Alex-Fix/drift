from drift_host.airplay import Device
from drift_host.protocol import NAME


def utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def test_a_long_astral_name_is_cut_to_the_limit_in_utf16_units() -> None:
    message = Device("AA:BB", "\U0001f4fa" * 300).to_message()
    name = str(message["name"])
    assert name == "\U0001f4fa" * 128  # 128 emoji = 256 units; never half of one
    assert utf16_units(name) <= NAME.max_len


def test_a_cut_never_splits_a_surrogate_pair() -> None:
    message = Device("AA:BB", "a" + "\U0001f4fa" * 200).to_message()
    name = str(message["name"])
    assert utf16_units(name) == 255  # the 128th emoji would need 257
    name.encode("utf-8")  # a lone surrogate would raise here


def test_a_long_model_is_cut_too() -> None:
    message = Device("AA:BB", "TV", "m" * 400).to_message()
    assert message["model"] == "m" * 256


def test_short_names_are_sent_unchanged() -> None:
    assert Device("AA:BB", "Living Room", "Apple TV 4K").to_message()["name"] == "Living Room"


def test_a_lone_surrogate_in_a_name_is_replaced_so_the_list_can_still_be_sent() -> None:
    message = Device(id="a", name="TV \ud83d").to_message()
    assert message["name"] == "TV \ufffd"
    str(message["name"]).encode("utf-8")  # would raise on a lone surrogate
