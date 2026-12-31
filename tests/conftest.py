import pytest

from contr52.robots import CreoleRobot


@pytest.fixture(scope="session")
def robot():
    return CreoleRobot()


@pytest.fixture(scope="session")
def quick():
    return CreoleRobot(quick=True)
