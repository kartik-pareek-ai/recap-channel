from src import downloader


def test_is_cc_by_license():
    assert downloader.is_cc_by_license("Creative Commons Attribution license (reuse allowed)") is True
    assert downloader.is_cc_by_license("Standard YouTube License") is False
    assert downloader.is_cc_by_license(None) is False
    assert downloader.is_cc_by_license("") is False
