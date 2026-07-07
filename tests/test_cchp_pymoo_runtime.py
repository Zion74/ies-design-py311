from cchp_pymoo.runtime import NUMERIC_THREAD_DEFAULTS, configure_single_threaded_numerics


def test_configure_single_threaded_numerics_sets_defaults(monkeypatch):
    for name in NUMERIC_THREAD_DEFAULTS:
        monkeypatch.delenv(name, raising=False)

    configure_single_threaded_numerics()

    for name, value in NUMERIC_THREAD_DEFAULTS.items():
        assert __import__("os").environ[name] == value


def test_configure_single_threaded_numerics_preserves_existing_values(monkeypatch):
    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "2")

    configure_single_threaded_numerics()

    assert __import__("os").environ["OPENBLAS_NUM_THREADS"] == "2"
