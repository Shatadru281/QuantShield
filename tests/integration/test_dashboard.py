from pathlib import Path
from streamlit.testing.v1 import AppTest


def test_dashboard_runs_from_engine_and_controls_work():
    app = Path(__file__).resolve().parents[2] / 'dashboard/app.py'
    at = AppTest.from_file(str(app), default_timeout=60).run()
    assert not at.exception
    assert at.metric[4].value == '0'
    at.selectbox[0].select('fixed')
    at.button[0].click().run()
    assert not at.exception
    assert at.session_state['result'].config['strategy'] == 'fixed'
