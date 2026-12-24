import pytest

from jks_cloudflare_pages import PagesDeployer
from jks_cloudflare_pages.testing import FakePagesServer


@pytest.fixture
def server():
    with FakePagesServer(token="t") as s:
        yield s


@pytest.fixture
def make_deployer(server):
    def make(**kwargs):
        kwargs.setdefault("sleep", lambda _s: None)
        return PagesDeployer("t", "acc", "proj", base_url=server.base_url, **kwargs)
    return make
