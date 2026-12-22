from src import channels


def test_default_channels_are_eight_english():
    assert len(channels.DEFAULT_CHANNELS) == 8
    assert all(c["language"] == "en" for c in channels.DEFAULT_CHANNELS)


def test_get_channels_language_filter():
    en = channels.get_channels("en")
    assert len(en) == 8
    hi = channels.get_channels("hi")
    assert len(hi) == 1
    assert hi[0]["key"] == "tohid_explain"


def test_get_channels_by_key():
    res = channels.get_channels("all", keys=["manga_explained"])
    assert len(res) == 1
    assert res[0]["key"] == "manga_explained"


def test_find_channel():
    c = channels.find_channel("Anime Recap")
    assert c is not None
    assert c.get("id") == "UCoAgvm2dAHyOLL_ng4IwpOA"


def test_all_channels_includes_hindi():
    assert len(channels.ALL_CHANNELS) == 9
