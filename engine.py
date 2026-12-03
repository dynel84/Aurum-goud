import math
from datetime import timedelta

def fresh(timestamp, now, max_age):
    age = now - timestamp
    return timedelta(0) <= age <= max_age

def safety(now, events, confirmed_until, minutes=30):
    if confirmed_until is None or confirmed_until < now + timedelta(minutes=minutes):
        return False, "Kalender niet bevestigd"
    if any(abs((event-now).total_seconds()) <= minutes*60 for event in events):
        return False, "Belangrijk economisch nieuws binnen veiligheidsvenster"
    return True, "Handmatig gecontroleerd nieuwsvenster"

def evaluate(p, ema50, ema200, rsi, atr, high20, low20, high60, low60, dollar, rate, direction):
    s = 1 if direction == "Long" else -1
    trend = s*(p-ema50)>0 and s*(ema50-ema200)>0
    macro = None if dollar is None or rate is None else s*dollar<0 and s*rate<0
    entry = (50<rsi<70 and p>high20) if s==1 else (30<rsi<50 and p<low20)
    stop = p-s*1.5*atr
    target = high60 if s==1 else low60
    ratio = s*(target-p)/(1.5*atr) if atr>0 else None
    risk = ratio is not None and math.isfinite(ratio) and ratio>=2
    return dict(trend=trend, macro=macro, entry=entry, risk=risk, stop=stop, target=target, ratio=ratio)

def candidate(result, data_ok, news_ok):
    return data_ok and news_ok and all(result[k] is True for k in ("trend","macro","entry","risk"))
