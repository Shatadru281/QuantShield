from quantshield.analytics.features import FeatureEngine
from quantshield.core.config import Config
from quantshield.core.events import EventLoop
from quantshield.core.models import Snapshot, Trade, Side
from quantshield.exchange.engine import Exchange


def test_consumer_watermark_preserves_trades_across_empty_book():
    exchange = Exchange(EventLoop(), Config())
    engine = FeatureEngine()
    exchange.trades.append(Trade(1, 100, 100, 3, Side.BUY))
    invalid = Snapshot(100, 100, (), (), tuple(exchange.trades))
    assert not engine.update(invalid, [], 0, 40).valid
    assert engine.last_trade == 0
    delivered = exchange.snapshot(since_sequence=engine.last_trade).trades
    valid = Snapshot(200, 200, ((99, 5),), ((101, 5),), delivered)
    feature = engine.update(valid, [], 0, 40)
    assert feature.aggressive_buy == 3
    assert engine.last_trade == 1
    assert exchange.snapshot(since_sequence=engine.last_trade).trades == ()
