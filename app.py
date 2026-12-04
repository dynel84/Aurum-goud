import streamlit as st
import pandas as pd
import yfinance as yf
import requests
from datetime import datetime, timedelta, timezone
from io import StringIO
from html import escape
from engine import evaluate, fresh, safety, candidate

st.set_page_config(page_title="AURUM V2", layout="wide")
st.markdown("""<style>
.block-container {max-width:1100px;padding-top:2rem}
h1,h2,h3 {color:#b88b43}
[data-testid="stMetric"] {border:1px solid #806538;border-radius:12px;padding:12px}
.aurum-help-row {position:relative;margin:0 0 .45rem}
.aurum-help {display:inline-block;vertical-align:middle}
.aurum-help summary {
    display:inline-flex;align-items:center;justify-content:center;
    width:28px;height:28px;list-style:none;cursor:pointer;color:inherit
}
.aurum-help summary::-webkit-details-marker {display:none}
.aurum-help-icon {
    display:inline-grid;place-items:center;width:18px;height:18px;
    border:1px solid #b88b43;border-radius:50%;font-size:.75rem;font-weight:700
}
.aurum-help summary:focus-visible {outline:2px solid #b88b43;border-radius:50%}
.aurum-help-text {
    display:none;position:absolute;z-index:5;top:100%;left:0;
    width:min(100%, 28rem);padding:.65rem .8rem;box-sizing:border-box;
    background:#272119;color:#fff4df;border:1px solid #b88b43;
    border-radius:8px;font-size:.875rem;overflow-wrap:anywhere
}
.aurum-help[open] + .aurum-help-text,
.aurum-help:has(summary:focus-visible) + .aurum-help-text {display:block}
@media (hover:hover) and (pointer:fine) {
    .aurum-help:hover + .aurum-help-text,
    .aurum-help-text:hover {display:block}
}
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

def help_row(key, label, explanation, prefix="", detail=""):
    tooltip_id = f"aurum-help-{key}"
    st.markdown(
        f'<div class="aurum-help-row">{escape(prefix)}<strong>{escape(label)}</strong> '
        f'<details class="aurum-help"><summary aria-label="Uitleg over {escape(label)}" '
        f'aria-describedby="{tooltip_id}"><span class="aurum-help-icon" aria-hidden="true">?</span>'
        f'</summary></details><span class="aurum-help-text" id="{tooltip_id}">'
        f'{escape(explanation)}</span>{escape(detail)}</div>',
        unsafe_allow_html=True,
    )


CHECK_HELP = {
    "trend": "EMA50 en EMA200 zijn gemiddelden van de slotkoers over 50 en 200 koersbalken. Recente koersen tellen zwaarder mee. Bij long moet de slotkoers boven EMA50 staan en EMA50 boven EMA200. Bij short geldt de omgekeerde volgorde.",
    "macro": "DXY meet de kracht van de Amerikaanse dollar tegenover een mandje valuta. De reële rente is hier de Amerikaanse tienjaarsrente gecorrigeerd voor verwachte inflatie. Voor long moeten beide zijn gedaald ten opzichte van de vorige meting. Voor short moeten beide zijn gestegen. Een wit rondje betekent dat minstens één meting ontbreekt.",
    "entry": "RSI meet hoe sterk recente stijgingen zijn ten opzichte van recente dalingen, op een schaal van 0 tot 100. Long vraagt een RSI boven 50 en onder 70 én een slotkoers boven de hoogste koers van de vorige 20 balken. Short vraagt een RSI boven 30 en onder 50 én een slotkoers onder de laagste koers van die balken.",
    "risk": "R is de afstand tussen de slotkoers en de stop. De stop ligt op 1,5 × ATR. Het doel is de hoogste koers van de vorige 60 balken bij long en de laagste bij short. Dit vinkje wordt groen als het doel in de gewenste richting minstens twee keer zo ver weg ligt als de stop, vóór kosten.",
}

help_row("timeframe", "Timeframe", "De duur van één koersbalk. H1 is één uur, H4 vier uur en D1 één dag. Een gemiddelde over 50 balken beslaat daardoor een andere periode per instelling.")
tf=st.radio("Timeframe",["H1","H4","D1"],index=1,horizontal=True,label_visibility="collapsed")
auto=st.toggle("Automatisch verversen (60 seconden)",value=True)
if st.button("Ververs nu"):
    st.cache_data.clear()
with st.expander("Economisch veiligheidsfilter",expanded=True):
    help_row("news", "Nieuwscheck", "De app gebruikt de publicatietijden die je zelf invoert. De check blokkeert het signaal als er belangrijk nieuws is binnen 30 minuten vóór of na de controle, of als je kalenderbevestiging minder dan 30 minuten geldig blijft.")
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
        st.caption(f"Laatste bronbar: {latest} | Signaalbar: {d.index[-1]}")
        help_row("rsi", "RSI", "Meet de verhouding tussen recente koersstijgingen en -dalingen op een schaal van 0 tot 100. De instapcheck gebruikt het bereik 50–70 bij long en 30–50 bij short, zonder de grenswaarden.", detail=f" {rsi:.1f}")
        help_row("atr", "ATR", "Meet hoe sterk de koers gemiddeld beweegt per balk, inclusief sprongen sinds de vorige slotkoers. De waarde is in dollars per ounce. AURUM gebruikt 1,5 keer ATR als afstand tot de stop.", detail=f" {atr:.2f}")
        st.line_chart(d[["Close","EMA50","EMA200"]].tail(120))
        if not data_ok: st.error("BLOCK — koersdata verouderd of tijdstempel ongeldig")
        else: st.info("Koersdata binnen ingestelde tijdslimiet; geen garantie op realtime data")
        if not news_ok: st.warning("BLOCK — "+news_detail)
        else: st.info(news_detail)
        cols=st.columns(2)
        for col,direction in zip(cols,["Long","Short"]):
            result=evaluate(p,float(d.EMA50.iloc[-1]),float(d.EMA200.iloc[-1]),rsi,atr,float(d.High.iloc[-21:-1].max()),float(d.Low.iloc[-21:-1].min()),float(d.High.iloc[-61:-1].max()),float(d.Low.iloc[-61:-1].min()),dollar,rate,direction)
            with col:
                direction_help = "Een trade die profiteert van een stijgende goudprijs." if direction == "Long" else "Een trade die profiteert van een dalende goudprijs."
                help_row(f"{direction}-direction", direction.upper(), direction_help)
                keys=["trend","macro","entry","risk"]
                st.metric("Voorwaarden",f"{sum(result[k] is True for k in keys)}/4")
                details=[("Trend","Koers en EMA50/200 in dezelfde richting"),("Macro",macro_detail),("Instap",f"RSI {rsi:.1f}; uitbraak vorige 20 bars"),("Risico/rendement","Doel: uiterste koers vorige 60 bars; stop: 1,5 ATR; minimaal 2R")]
                for k,(label,detail) in zip(keys,details):
                    v=result[k]
                    status = "⚪" if v is None else "✅" if v else "❌"
                    help_row(f"{direction}-{k}", label, CHECK_HELP[k], prefix=f"{status} ", detail=f" — {detail}")
                help_row(f"{direction}-stop", "Stop", "Het berekende uitstapniveau als de koers tegen de gekozen richting in beweegt. Bij een echte order kan de uitvoeringsprijs afwijken.", detail=f" {result['stop']:.2f}")
                help_row(f"{direction}-target", "Doel", "Een historisch koersniveau waar de app de mogelijke winst mee berekent. Het is het hoogste of laagste punt van de vorige 60 koersbalken.", detail=f" {result['target']:.2f}")
                if result["ratio"] is not None:
                    help_row(f"{direction}-ratio", "R/R", "Verhouding tussen de afstand tot het koersdoel en de afstand tot de stop. Bij 2,00 ligt het doel in de gekozen richting twee keer zo ver weg als de stop. Het getal zegt niets over de kans dat het doel wordt geraakt.", detail=f" {result['ratio']:.2f}")
                if not data_ok or not news_ok: st.error("BLOCK")
                elif candidate(result,data_ok,news_ok): st.success("Onderzoekskandidaat — handmatige controle")
                else: st.warning("WAIT")
        st.caption("Koersdoelen zijn historische niveaus, geen voorspellingen. Geen orders, geen bewezen rendement. Controleer brokerkoers, spreads en nieuws.")
    except Exception as e:
        st.error(f"BLOCK — geen betrouwbaar signaal: {e}")
dashboard()
