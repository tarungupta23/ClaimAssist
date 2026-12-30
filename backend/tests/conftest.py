def pytest_addoption(parser):
    parser.addoption(
        "--live-target", choices=["migration-test"], default=None,
        help="Explicitly enable the isolated PostgreSQL rehearsal tests.",
    )
