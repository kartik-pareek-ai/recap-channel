from src import downloader


from src import channels


def test_is_cc_by_license():
    assert downloader.is_cc_by_license("Creative Commons Attribution license (reuse allowed)") is True
    assert downloader.is_cc_by_license("Standard YouTube License") is False
    assert downloader.is_cc_by_license(None) is False
    assert downloader.is_cc_by_license("") is False


def test_video_belongs_to_channel_by_id():
    ch = channels.find_channel("tohid_explain")
    info = {"channel_id": "UCAU_YnLXXQOAVljYHh-ygRA", "uploader_id": "@TohidExplain"}
    assert downloader.video_belongs_to_channel(info, ch) is True


def test_video_belongs_to_channel_rejects_other_channel():
    ch = channels.find_channel("tohid_explain")
    info = {"channel_id": "UCsomebodyelse", "uploader_id": "@other"}
    assert downloader.video_belongs_to_channel(info, ch) is False


def test_video_belongs_to_channel_bad_input():
    assert downloader.video_belongs_to_channel(None, None) is False
