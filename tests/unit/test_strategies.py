from dataclasses import replace
from math import log
import pytest
from quantshield.analytics.features import FeatureEngine, Features, RollingMoments
from quantshield.analytics.toxicity import StatisticalToxicity
from quantshield.agents.strategies import Adaptive, AvellanedaStoikov, avellaneda_stoikov
from quantshield.core.config import Config, StrategyConfig
from quantshield.core.models import Fill, PortfolioView, Side, Snapshot, Trade


def snap(time=100, bid=99, ask=101):
    return Snapshot(time, time, ((bid, 10),), ((ask, 10),))


def test_model_independent_reference():
    r, spread = avellaneda_stoikov(100, 3, .1, 2, 5, .5)
    assert r == pytest.approx(94)
    assert spread == pytest.approx(2 + 20 * log(1.2))
    assert avellaneda_stoikov(100, 0, 1e-14, 0, 1, .5)[1] == pytest.approx(4)


@pytest.mark.parametrize("gamma,sigma,tau,k", [(0, 1, 1, 1), (1, -1, 1, 1), (1, 1, -1, 1), (1, 1, 1, 0), (float('nan'), 1, 1, 1), (1, float('inf'), 1, 1)])
def test_model_domain(gamma, sigma, tau, k):
    with pytest.raises(ValueError):
        avellaneda_stoikov(100, 1, gamma, sigma, tau, k)


def test_inventory_skew_and_extreme_sigma():
    a = AvellanedaStoikov(StrategyConfig())
    f = Features(valid=True, mid=100, sigma=1)
    long = a.decide(snap(), PortfolioView(5, 0, 0, False), f)
    short = a.decide(snap(), PortfolioView(-5, 0, 0, False), f)
    assert long[0].price < short[0].price and long[1].price < short[1].price
    assert a.decide(snap(), PortfolioView(40, 0, 0, False), replace(f, sigma=1e300)) == ()


def test_directional_toxicity_and_sizes():
    d = StatisticalToxicity()
    sell = Features(valid=True, ofi=-2, aggressive_sell=100, momentum=-4, sigma=3)
    buy = replace(sell, ofi=2, aggressive_buy=100, aggressive_sell=0, momentum=4)
    assert d.score(sell).bid > d.score(sell).ask
    assert d.score(buy).ask > d.score(buy).bid
    a = Adaptive(StrategyConfig())
    quotes = a.decide(snap(), PortfolioView(10, 0, 0, False), sell)
    assert all(0 < q.quantity <= 4 and type(q.price) is int for q in quotes)
    assert a.refresh(sell) < a.config.refresh_ms


def test_markout_only_available_after_horizon():
    engine = FeatureEngine(markout_ms=1000)
    fill = Fill("x", "o", Side.BUY, 2, 100, 0, 100, True)
    before = engine.update(snap(1099, 94, 96), [fill], 2, 40)
    assert before.bid_markout == 0 and not engine.markouts
    after = engine.update(snap(1100, 94, 96), [fill], 2, 40)
    assert after.bid_markout == -5 and len(engine.markouts) == 1


def test_ofi_and_microprice_reference():
    engine = FeatureEngine()
    engine.update(Snapshot(100, 100, ((99, 10),), ((101, 10),)), [], 0, 40)
    f = engine.update(Snapshot(200, 200, ((99, 15),), ((101, 5),)), [], 0, 40)
    assert f.microprice == 100.5 and f.ofi == .25  # mean of initial 0 and normalized 10/20


def test_rolling_window_reference():
    r = RollingMoments(3)
    for value in [1, 2, 3, 4]:
        r.add(value)
    assert r.mean == 3 and r.variance == 1


@pytest.mark.parametrize("market", [snap(bid=float('nan')), snap(ask=float('inf')), snap(bid=102),
                                   Snapshot(100, 101, ((99, 10),), ((101, 10),)),
                                   Snapshot(100, 100, ((99, -1),), ((101, 10),))])
def test_invalid_public_data_fail_safe(market):
    assert market.mid is None
    assert not FeatureEngine().update(market, [], 0, 40).valid


def test_snapshot_has_no_privileged_information():
    assert set(Snapshot.__dataclass_fields__) == {"time_ms", "data_time_ms", "bids", "asks", "trades", "cancellations"}
    assert not hasattr(Adaptive(StrategyConfig()), '_exchange')


@pytest.mark.parametrize("config", [replace(Config(), tick_value=0), replace(Config(), lot=0),
                                     replace(Config(), execution_latency_ms=-1),
                                     replace(Config(), quoting=replace(StrategyConfig(), gamma=float('nan')))])
def test_configuration_validation(config):
    with pytest.raises(ValueError):
        config.validate()
