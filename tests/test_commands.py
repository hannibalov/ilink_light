"""Protocol encoder/decoder tests (no Home Assistant needed)."""
from custom_components.ilink_light.commands import (
    ColorTempLevelUtil,
    Commands,
    Response,
    Scenes,
)


def test_known_command_frames():
    assert Commands.status() == "55aa01081506dc"
    assert Commands.on().startswith("55aa010805")
    assert Commands.off().startswith("55aa010805")


def test_crc_makes_frame_sum_0xff():
    for cmd in (Commands.on(), Commands.rgb(1, 2, 3), Commands.scene(5), Commands.brightness(77)):
        assert sum(bytes.fromhex(cmd)) & 0xFF == 0xFF


def test_brightness_clamped():
    assert Commands.brightness(999) == Commands.brightness(255)
    assert Commands.brightness(0) == Commands.brightness(1)


def test_color_temp_levels():
    assert ColorTempLevelUtil.color_temp_to_level(9000) == 1
    assert ColorTempLevelUtil.color_temp_to_level(6000) == 1
    assert ColorTempLevelUtil.color_temp_to_level(1000) == 5
    assert ColorTempLevelUtil.level_to_color_temp(3) == 4000


def test_parse_status():
    status = Response.parse_status(bytearray.fromhex("55aa098815aaaaaaffffff01" + "05ed6c"))
    assert status.on is True
    assert status.rgb == (0xAA, 0xAA, 0xAA)
    assert status.brightness == 0xFF
    assert status.temp_level == 3


def test_scenes_roundtrip():
    assert Scenes.name_to_id(Scenes.id_to_name(7)) == 7
