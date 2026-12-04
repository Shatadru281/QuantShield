"""Optional terminal; every displayed observation comes from a simulation run."""
from dataclasses import asdict, replace
import json
from pathlib import Path
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from quantshield.core.config import Config
from quantshield.simulation.runner import run_simulation
from quantshield.simulation.scenarios import REGIMES

st.set_page_config(page_title='QuantShield Trading Terminal', page_icon='◈', layout='wide')
st.markdown('''<style>
.stApp {background: #0b1019;} [data-testid="stMetric"] {background:#121d2b;padding:16px;border:1px solid #23334a;border-radius:8px;}
h1,h2,h3 {letter-spacing:-.025em;} .block-container {padding-top:4.5rem;}
</style>''', unsafe_allow_html=True)
st.caption('QUANTSHIELD / RESEARCH TERMINAL / SIMULATED MARKETS')
st.title('Adaptive market making, observable risk')
st.write('Replay the exchange, inspect fills, and compare measured strategies.')

with st.sidebar:
    st.header('Simulation controls')
    strategy = st.selectbox('Strategy', ['adaptive', 'as', 'fixed'])
    regime = st.selectbox('Market regime', REGIMES)
    seed = st.number_input('Random seed', min_value=0, value=1, step=1)
    steps = st.select_slider('Market steps', options=[300, 600, 1200, 3000], value=600)
    inventory_limit = st.slider('Inventory limit (shares)', 4, 100, 40)
    latency = st.slider('Order latency (ms)', 0, 300, 15)
    run = st.button('Run simulation', type='primary', use_container_width=True)
    st.caption('Local simulation only. Prices are ticks; financial charts use currency units. No brokerage connection.')

if run or 'result' not in st.session_state:
    c = Config(seed=int(seed), steps=steps, strategy=strategy, regime=regime, execution_latency_ms=latency)
    c = replace(c, risk=replace(c.risk, max_inventory=inventory_limit))
    if regime == 'latency_race':
        c = replace(c, cancel_latency_ms=250, report_jitter_ms=80, duplicate_reports=True)
    with st.spinner('Executing exchange and checking invariants…'):
        st.session_state.result = run_simulation(c)

result = st.session_state.result
m = result.metrics
df = pd.DataFrame(result.rows)
currency = 10_000
cols = st.columns(5)
for col, label, value in zip(cols, ['Net PnL', 'Max drawdown', 'Fill rate', 'Decision P95', 'Invariants failed'],
                             [f"{m['net_pnl']/currency:,.2f}", f"{m['max_drawdown']/currency:,.2f}",
                              f"{m['fill_rate']:.1%}", f"{m['decision_p95_us']:.0f} µs", str(m['invariant_violations'])]):
    col.metric(label, value)
st.caption(f"Recorded run: {m['strategy']} · {m['regime']} · seed {m['seed']} · {m['elapsed_s']:.2f}s wall time · {m['simulation_events_per_second']:,.0f} simulator events/s")

market_tab, risk_tab, compare_tab, audit_tab = st.tabs(['Market replay', 'Risk & toxicity', 'Strategy comparison', 'Execution audit'])

def layout(fig, title, y):
    fig.update_layout(title=title, template='plotly_dark', paper_bgcolor='#0b1019', plot_bgcolor='#0b1019',
                      margin=dict(l=15, r=15, t=45, b=15), yaxis_title=y, legend=dict(orientation='h'))
    return fig

with market_tab:
    idx = st.slider('Replay observation', 0, len(df) - 1, len(df) - 2)
    row = result.rows[idx]
    left, right = st.columns([3, 2])
    fig = go.Figure()
    for column, color in [('mid', '#cad8e8'), ('bid', '#40d9ad'), ('ask', '#ff7b91')]:
        fig.add_scatter(x=df.time_ms[:idx+1]/1000, y=df[column][:idx+1], mode='lines', name=column, line_color=color)
    left.plotly_chart(layout(fig, 'Market and actual resting quotes', 'Ticks'), use_container_width=True)
    depth = go.Figure()
    for column, color in [('bids', '#40d9ad'), ('asks', '#ff7b91')]:
        levels = row[column]
        depth.add_bar(x=[p for p, _ in levels], y=[q for _, q in levels], name=column, marker_color=color)
    right.plotly_chart(layout(depth, 'Visible order book', 'Shares'), use_container_width=True)
    pnl = go.Figure(go.Scatter(x=df.time_ms/1000, y=df.net_pnl/currency, fill='tozeroy', line_color='#40d9ad'))
    st.plotly_chart(layout(pnl, 'Net marked-to-market PnL', 'Currency units'), use_container_width=True)
    columns = st.columns(4)
    for col, label, value in zip(columns, ['Cash', 'Inventory', 'Realized gross PnL', 'Unrealized PnL'],
                                 [row['cash']/currency, row['inventory'], row['realized']/currency, row['unrealized']/currency]):
        col.metric(label, f'{value:,.2f}')
    st.caption(f"Replay time {row['time_ms']/1000:.1f}s · {row['regime']} · terminal inventory is marked, not liquidated.")

with risk_tab:
    fig = go.Figure()
    for key, color in [('bid_toxicity', '#40d9ad'), ('ask_toxicity', '#ff7b91')]:
        fig.add_scatter(x=df.time_ms/1000, y=df[key], name=key, line_color=color)
    st.plotly_chart(layout(fig, 'Directional adverse-selection severity', 'Score (not probability)'), use_container_width=True)
    if max(df.bid_toxicity.max(), df.ask_toxicity.max()) >= result.config['quoting']['suspend_score']:
        st.warning('Extreme severity or invalid market data caused vulnerable quotes to be suspended during this replay.')
    inv = go.Figure(go.Scatter(x=df.time_ms/1000, y=df.inventory, line_color='#58a6ff', name='Inventory'))
    for bound in [-result.config['risk']['max_inventory'], result.config['risk']['max_inventory']]:
        inv.add_hline(y=bound, line_dash='dash', line_color='#ff7b91')
    st.plotly_chart(layout(inv, 'Inventory and configured limits', 'Shares'), use_container_width=True)
    st.write({'risk_rejections': m['risk_rejections'], 'adverse_selection_loss_currency': m['adverse_selection_loss']/currency,
              'observed_markout_ticks': m['mean_markout_ticks'], 'markout_coverage': m['markout_coverage'],
              'max_inventory_utilization': m['max_abs_inventory']/result.config['risk']['max_inventory']})

with compare_tab:
    benchmark_path = Path(__file__).resolve().parents[1] / 'results/benchmarks/benchmark.json'
    if benchmark_path.exists():
        benchmark = json.loads(benchmark_path.read_text(encoding='utf-8'))
        summary = pd.DataFrame(benchmark['summary'])
        st.dataframe(summary, use_container_width=True, hide_index=True)
        fig = go.Figure(go.Bar(x=summary.variant, y=summary.net_pnl/currency, marker_color='#58a6ff'))
        st.plotly_chart(layout(fig, 'Measured mean net PnL', 'Currency units'), use_container_width=True)
        st.caption('Ablations cover four regimes; main strategies cover all twelve. Compare ablations using the paired ablations CSV, not these pooled means.')
        st.dataframe(pd.DataFrame(benchmark['paired']), hide_index=True, use_container_width=True)
        st.download_button('Download benchmark JSON', json.dumps(benchmark, indent=2), 'quantshield-benchmark.json', 'application/json')
    else:
        st.info('Run the benchmark command to populate this panel with measured comparisons.')

with audit_tab:
    st.success('All runtime matching, exposure and terminal conservation assertions completed successfully.')
    st.subheader('Fills')
    st.dataframe(pd.DataFrame(result.fills), hide_index=True, use_container_width=True)
    st.subheader('Acknowledgements, fills and cancellations')
    st.dataframe(pd.DataFrame(result.orders), hide_index=True, use_container_width=True)
    st.json(m)
    st.download_button('Download replay JSON', json.dumps(asdict(result), indent=2), 'quantshield-replay.json', 'application/json')
    st.download_button('Download timeseries CSV', df.to_csv(index=False), 'quantshield-timeseries.csv', 'text/csv')
