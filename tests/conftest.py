import pytest
from quantshield.provenance import source_sha256


@pytest.fixture(scope='session', autouse=True)
def record_source_identity(record_testsuite_property):
    record_testsuite_property('source_sha256', source_sha256())
