import streamlit as st
import pandas as pd
import yfinance as yf
import requests
from datetime import datetime, timedelta, timezone
from io import StringIO
from engine import evaluate, fresh, safety, candidate

st.set_page_config(page_title="AURUM V2", layout="wide")
st.markdown("""<style>
.block-container {max-width:1100px;padding-top:2rem}
h1,h2,h3 {color:#b88b43}
[data-testid="stMetric"] {border:1px solid #806538;border-radius:12px;padding:12px}
@media(max-width:640px){.block-container{padding:1rem}}
</style>""",unsafe_allow_html=True)
st.title("AURUM | V2.0")
st.caption("Gold Trading Intelligence • onderzoek • GC=F goudfutures, geen XAU/USD brokerfeed")
@st.cache_data(ttl=60)
def prices(symbol,period,interval):
    d=yf.Ticker(symbol).history(period=period,interval=interval,auto_adjust=False)
    if d.empty: raise ValueError("Geen koersdata")
    return d.dropna(subset=["Close"])
@st.cache_data(ttl=3600)
def realrate():
    r=requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv",params={"id":"DFII10"},timeout=15)
    r.raise_for_status()
    d=pd.read_csv(StringIO(r.text))
    d["DFII10"]=pd.to_numeric(d["DFII10"],errors="coerce")
    return d.dropna().tail(2)

tf=st.radio("Timeframe",["H1","H4","D1"],index=1,horizontal=True)
auto=st.toggle("Automatisch verversen (60 seconden)",value=True)
if st.button("Ververs nu"):
    st.cache_data.clear()
with st.expander("Economisch veiligheidsfilter",expanded=True):
    st.markdown("Controleer zelf de kalender voor Fed, CPI, PCE en arbeidsmarktcijfers. Zonder bevestiging blijft het signaal geblokkeerd. Alle tijden in UTC.")
    st.link_button("Officiële Fed-kalender","https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm")
    st.link_button("BLS publicatiekalender","https://www.bls.gov/schedule/")
    st.link_button("BEA publicatiekalender","https://www.bea.gov/news/schedule")
    raw=st.text_area("Belangrijke publicaties (UTC, één per regel: YYYY-MM-DD HH:MM)")
    if st.button("Kalender gecontroleerd voor komende 2 uur"):
        try:
            st.session_state.events=[datetime.strptime(x.strip(),"%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc) for x in raw.splitlines() if x.strip()]
            st.session_state.confirmed_until=datetime.now(timezone.utc)+timedelta(hours=2)
            st.session_state.calendar_raw=raw
        except ValueError:
            st.session_state.confirmed_until=None
            st.error("Ongeldige datum of tijd")
    if st.session_state.get("calendar_raw")!=raw:
        st.session_state.confirmed_until=None

@st.fragment(run_every="60s" if auto else None)
def dashboard():
    now=datetime.now(timezone.utc)
    news_ok,news_detail=safety(now,st.session_state.get("events",[]),st.session_state.get("confirmed_until"))
    st.caption("Laatste controle UTC: "+now.strftime("%Y-%m-%d %H:%M:%S"))
    try:
        d=prices("GC=F","60d" if tf!="D1" else "2y","1h" if tf!="D1" else "1d").copy()
        d.index=d.index.tz_convert("UTC")
        if tf=="H4":
            d=d.resample("4h").agg({"Open":"first","High":"max","Low":"min","Close":"last"}).dropna()
        latest=d.index[-1].to_pydatetime()
        hours={"H1":1,"H4":4,"D1":24}[tf]
        data_ok=fresh(latest,now,timedelta(hours=hours+1))
        d=d.iloc[:-1].copy()
        if len(d)<201: raise ValueError("Onvoldoende historie")
        data_ok=data_ok and fresh(d.index[-1].to_pydatetime(),now,timedelta(hours=2*hours+1))
        c=d.Close
        d["EMA50"]=c.ewm(span=50,adjust=False).mean()
        d["EMA200"]=c.ewm(span=200,adjust=False).mean()
        delta=c.diff()
        gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
        loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean()
        rsi=float((100-100/(1+gain/loss)).iloc[-1])
        atr=float(pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1).ewm(alpha=1/14,adjust=False).mean().iloc[-1])
        p=float(c.iloc[-1])
        dollar=rate=None
        macro_detail="Macrodata onbekend of verouderd"
        try:
            dx=prices("DX-Y.NYB","1mo","1d").iloc[:-1]
            rr=realrate()
            if fresh(dx.index[-1].to_pydatetime(),now,timedelta(days=5)) and fresh(pd.to_datetime(rr.iloc[-1,0],utc=True).to_pydatetime(),now,timedelta(days=5)):
                dollar=float(dx.Close.iloc[-1]-dx.Close.iloc[-2])
                rate=float(rr.DFII10.iloc[-1]-rr.DFII10.iloc[-2])
                macro_detail=f"DXY {dollar:+.2f} ({dx.index[-1].date()}); reële rente {rate:+.2f} pp ({rr.iloc[-1,0]})"
        except Exception:
            pass
        st.metric("Laatste gebruikte slotkoers (USD)",f"{p:,.2f}")
        st.caption(f"Laatste bronbar: {latest} | Signaalbar: {d.index[-1]} | RSI {rsi:.1f} | ATR {atr:.2f}")
        st.line_chart(d[["Close","EMA50","EMA200"]].tail(120))
        if not data_ok: st.error("BLOCK — koersdata verouderd of tijdstempel ongeldig")
        else: st.info("Koersdata binnen ingestelde tijdslimiet; geen garantie op realtime data")
        if not news_ok: st.warning("BLOCK — "+news_detail)
        else: st.info(news_detail)
        cols=st.columns(2)
        for col,direction in zip(cols,["Long","Short"]):
            result=evaluate(p,float(d.EMA50.iloc[-1]),float(d.EMA200.iloc[-1]),rsi,atr,float(d.High.iloc[-21:-1].max()),float(d.Low.iloc[-21:-1].min()),float(d.High.iloc[-61:-1].max()),float(d.Low.iloc[-61:-1].min()),dollar,rate,direction)
            with col:
                st.subheader(direction.upper())
                keys=["trend","macro","entry","risk"]
                st.metric("Voorwaarden",f"{sum(result[k] is True for k in keys)}/4")
                details=[("Trend","Koers en EMA50/200 in dezelfde richting"),("Macro",macro_detail),("Instap",f"RSI {rsi:.1f}; uitbraak vorige 20 bars"),("Risico/rendement","Doel: uiterste koers vorige 60 bars; stop: 1,5 ATR; minimaal 2R")]
                for k,(label,detail) in zip(keys,details):
                    v=result[k]
                    st.markdown(("⚪" if v is None else "✅" if v else "❌")+" **"+label+"** — "+detail)
                st.write(f"Stop: {result['stop']:.2f} | Doel: {result['target']:.2f}")
                if result["ratio"] is not None: st.write(f"R/R: {result['ratio']:.2f}")
                if not data_ok or not news_ok: st.error("BLOCK")
                elif candidate(result,data_ok,news_ok): st.success("Onderzoekskandidaat — handmatige controle")
                else: st.warning("WAIT")
        st.caption("Koersdoelen zijn historische niveaus, geen voorspellingen. Geen orders, geen bewezen rendement. Controleer brokerkoers, spreads en nieuws.")
    except Exception as e:
        st.error(f"BLOCK — geen betrouwbaar signaal: {e}")
dashboard()
