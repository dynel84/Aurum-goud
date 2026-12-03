import streamlit as st
import pandas as pd
import yfinance as yf
import requests
st.set_page_config(page_title='AURUM',layout='wide')
st.title('AURUM | Gold Trading Intelligence')
st.caption('Onderzoeksdashboard • geen orders • indicatieve goudfuture-data (GC=F, Yahoo), geen brokerfeed')
@st.cache_data(ttl=60)
def prices(symbol,period,interval):
    d=yf.Ticker(symbol).history(period=period,interval=interval,auto_adjust=False)
    if d.empty: raise ValueError(f'Geen data voor {symbol}')
    return d.dropna(subset=['Close'])
@st.cache_data(ttl=3600)
def realrate():
    r=requests.get('https://fred.stlouisfed.org/graph/fredgraph.csv',params={'id':'DFII10'},timeout=15);r.raise_for_status()
    from io import StringIO
    d=pd.read_csv(StringIO(r.text)); d['DFII10']=pd.to_numeric(d['DFII10'],errors='coerce');return d.dropna().tail(2)
if st.button('Ververs marktdata'): st.cache_data.clear()
tf=st.radio('Timeframe',['H1','H4','D1'],horizontal=True,index=1)
direction=st.radio('Richting',['Long','Short'],horizontal=True)
s=1 if direction=='Long' else -1
try:
    d=prices('GC=F','60d' if tf!='D1' else '2y','1h' if tf!='D1' else '1d')
    if tf=='H4': d=d.resample('4h').agg({'Open':'first','High':'max','Low':'min','Close':'last'}).dropna()
    st.caption(f'Laatste beschikbare koersbar: {d.index[-1]} • laatste bar kan onvolledig zijn; signalen gebruiken voorgaande bar.')
    d=d.iloc[:-1].copy()
    if len(d)<201: raise ValueError('Onvoldoende historie voor EMA200')
    c=d.Close; d['EMA50']=c.ewm(span=50,adjust=False).mean();d['EMA200']=c.ewm(span=200,adjust=False).mean()
    delta=c.diff(); gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False,min_periods=14).mean();loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False,min_periods=14).mean();rsi=100-100/(1+gain/loss)
    atr=pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1).ewm(alpha=1/14,adjust=False).mean().iloc[-1]
    p=float(c.iloc[-1]); trend=s*(p-d.EMA50.iloc[-1])>0 and s*(d.EMA50.iloc[-1]-d.EMA200.iloc[-1])>0
    entry=(50<rsi.iloc[-1]<70 and p>d.High.iloc[-21:-1].max()) if s==1 else (30<rsi.iloc[-1]<50 and p<d.Low.iloc[-21:-1].min())
    st.metric('Laatste gebruikte slotkoers (USD)',f'{p:,.2f}');st.line_chart(d[['Close','EMA50','EMA200']].tail(150));st.caption(f'Signaalbar: {d.index[-1]} | RSI: {rsi.iloc[-1]:.1f} | ATR: {atr:.2f}')
    macro=None; macro_detail='Niet beschikbaar'
    try:
        dx=prices('DX-Y.NYB','1mo','1d').iloc[:-1]; rr=realrate(); change=dx.Close.iloc[-1]-dx.Close.iloc[-2]; rate=rr.DFII10.iloc[-1]-rr.DFII10.iloc[-2];macro=bool(s*change<0 and s*rate<0);macro_detail=f'DXY verandering {change:+.2f} ({dx.index[-1].date()}); reële rente {rate:+.2f} procentpunt ({rr.iloc[-1,0]})'
    except Exception as e: macro_detail=f'Data ontbreekt: {e}'
    stop=p-s*1.5*atr
    target=st.number_input('Zelf gekozen koersdoel (USD; 0 = onbekend)',min_value=0.0,value=0.0,step=1.0)
    ratio=s*(target-p)/abs(p-stop) if target>0 and atr>0 else None
    risk=None if ratio is None else ratio>=2
    checks=[('Trend',bool(trend),'Koers, EMA50 en EMA200 in dezelfde richting'),('Macro',macro,macro_detail),('Instap',bool(entry),'RSI en uitbraak van vorige 20 bars'),('Risico/rendement',risk,f'Indicatieve stop {stop:.2f}; R/R '+(f'{ratio:.2f}' if ratio is not None else 'onbekend'))]
    st.subheader(f'{sum(v is not None and bool(v) for _,v,_ in checks)}/4 voorwaarden')
    for name,v,detail in checks:
        st.write(('⚪' if v is None else '✅' if v else '❌')+' **'+name+'** — '+detail)
    st.info('Onderzoekskandidaat; handmatige controle vereist' if all(v is not None and bool(v) for _,v,_ in checks) else 'WAIT — onvoldoende bevestiging')
    st.warning('Geen automatisch nieuwsfilter of versheidscontrole in V1. Controleer tijdstempels, spreads en economische kalender. Geen bewezen strategie; koersdoel is handmatige invoer, geen voorspelling.')
except Exception as e: st.error(f'Geen betrouwbaar signaal mogelijk: {e}. Controleer de dataverbinding en probeer opnieuw.')
