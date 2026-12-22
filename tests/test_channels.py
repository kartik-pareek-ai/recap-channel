from src import channels


def test_default_channels_are_all_english_with_ids():
    assert len(channels.DEFAULT_CHANNELS) >= 8
    assert all(c["language"] == "en" for c in channels.DEFAULT_CHANNELS)
    assert all(c.get("id") for c in channels.DEFAULT_CHANNELS)


def test_get_channels_language_filter():
    assert len(channels.get_channels("en")) == len(channels.ENGLISH_CHANNELS)
    hi = channels.get_channels("hi")
    assert len(hi) == 1
    assert hi[0]["key"] == "tohid_explain"


def test_get_channels_by_key():
    res = channels.get_channels("all", keys=["god_tech"])
    assert len(res) == 1
    assert res[0]["key"] == "god_tech"


def test_find_channel_by_id():
    c = channels.find_channel("UChKeiVPQ8Xj8f3kU7Rtvm4g")
    assert c is not None
    assert c["name"] == "GOD TECH"


def test_all_channels_includes_hindi():
    assert len(channels.ALL_CHANNELS) == len(channels.ENGLISH_CHANNELS) + 1
