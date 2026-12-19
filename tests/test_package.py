import fampay_gateway


def test_version():
    assert fampay_gateway.__version__ == "2.1.0"


def test_all_exports_resolve():
    for name in fampay_gateway.__all__:
        assert hasattr(fampay_gateway, name), name


def test_removed_v1_names_are_gone():
    for name in ("Order", "NoFreeAmount"):
        assert not hasattr(fampay_gateway, name)
        assert name not in fampay_gateway.__all__
