"""Supplementary public community performance calendar, not a venue booking authority."""
import re,datetime as dt,unicodedata,difflib
from zoneinfo import ZoneInfo
from collections import defaultdict
import scan
FEED="https://wisconsintheater.com/calendar.ics"
CT=ZoneInfo("America/Chicago")
def unescape(s):
 return re.sub(r"\\([nN,;\\])",lambda m:"\n" if m[1] in "nN" else m[1],s)
def key(s):return re.sub(r"[^a-z0-9]+","",unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower())
def entries(raw):
 if not raw.startswith(b"BEGIN:VCALENDAR"):raise ValueError("Invalid community calendar")
 text=re.sub(r"\r?\n[ \t]","",raw.decode("utf-8-sig",errors="strict"))
 for chunk in text.split("BEGIN:VEVENT")[1:]:
  d={}
  for line in chunk.splitlines():
   if ":" not in line:continue
   field,value=line.split(":",1);d[field.split(";",1)[0]]=unescape(value)
  if d.get("CATEGORIES","").split(",")[0]!="Performance":continue
  if " — " not in d.get("SUMMARY",""):continue
  title,org=d["SUMMARY"].rsplit(" — ",1)
  if org.endswith(" (Sold out)"):org=org.removesuffix(" (Sold out)");d["soldout"]=True
  if d.get("STATUS","").upper()=="CANCELLED":d["cancelled"]=True
  d.update(title=title,org=org)
  yield d
def convert(s):
 try:
  if re.fullmatch(r"\d{8}",s):return dt.datetime.strptime(s,"%Y%m%d").date().isoformat(),""
  if s.endswith("Z"):
   d=dt.datetime.strptime(s,"%Y%m%dT%H%M%SZ").replace(tzinfo=dt.timezone.utc).astimezone(CT)
  else:d=dt.datetime.strptime(s,"%Y%m%dT%H%M%S")
  return d.date().isoformat(),d.strftime("%H:%M")
 except:return "",""
def load(raw,venues):
 byname={key(n):v for v in venues for n in v.get("wiTheaterNames",[])}
 groups=defaultdict(list)
 for d in entries(raw):
  v=byname.get(key(d["org"]))
  if not v:continue
  date,clock=convert(d.get("DTSTART",""));end,ec=convert(d.get("DTEND",""))
  if not date:continue
  # An all-day DTSTART/DTEND is an untimed production range; DTEND is exclusive.
  if not clock and end and end>date:end=(dt.date.fromisoformat(end)-dt.timedelta(days=1)).isoformat()
  else:end=date
  if not end or end<date:end=date
  if end<scan.TODAY.isoformat():continue
  if date<scan.TODAY.isoformat():date=scan.TODAY.isoformat()
  source=d.get("URL","")
  if not source.startswith("https://wisconsintheater.com/productions/"):continue
  m=re.search(r"(?:^|\n)Tickets:\s*(https://\S+)",d.get("DESCRIPTION",""))
  ticket=m[1] if m else ""
  location=d.get("LOCATION","").split(",")[0].strip()
  # Organizer is sometimes the only location known, or the first item is a street address.
  city=v["city"].split(",")[0]
  name=location if location and key(location)!=key(city) and not re.match(r"^\d",location) else v["name"]
  copied=dict(v,url=FEED)
  rec=scan.record(copied,d["title"],date,end,clock,source,ticket=ticket or source,venue=name,status="Canceled" if d.get("cancelled") else "Sold out" if d.get("soldout") else "Reported via Wisconsin Theater; verify venue")
  if rec:
   rec["communitySource"]="Wisconsin Theater"
   rec["organizer"]=d["org"]
   if d.get("LOCATION"):rec["venueAddress"]=d["LOCATION"]
   if ticket:rec["communityTicket"]=True
   groups[v["id"]].append(rec)
 return {k:scan.merge(rows) for k,rows in groups.items()}
def words(s):
 s=unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().lower()
 return [x for x in re.findall(r"[a-z0-9]+",s) if x not in {"the","a","an","and","of","at","by","with","mainstage","academy","presents","presented","production","performances","show"}]
def same_title(a,b):
 a,b=words(a),words(b)
 if not a or not b:return False
 if a==b:return True
 if len(a)>=2 and len(b)>=2 and (set(a)<=set(b) or set(b)<=set(a)):return True
 return len(a)>=2 and len(b)>=2 and difflib.SequenceMatcher(None," ".join(a)," ".join(b)).ratio()>=.85
def comparable(a,b):
 if a["endDate"]<b["date"] or b["endDate"]<a["date"]:return False
 if a["sourceId"]==b["sourceId"]:return same_title(a["title"],b["title"])
 if a["city"]!=b["city"]:return False
 # Across producers, require identical core title and substantial venue-name match.
 wa,wb=words(a["title"]),words(b["title"]);va,vb=key(a["venue"]),key(b["venue"])
 return bool(wa and wa==wb and min(len(va),len(vb))>=6 and (va in vb or vb in va))
def apply(rows,sources,groups,venues,old_rows=None):
 # Remove old community listings before cross-check; on a feed error the caller retains them.
 rows=[r for r in rows if not r.get("communitySource")]
 byid={v["id"]:v for v in venues};index=defaultdict(list);cityidx=defaultdict(list)
 for r in rows:
  index[r["sourceId"]].append(r);cityidx[r["city"]].append(r)
 for id,items in groups.items():
  s=sources.setdefault(id,dict(status="needs review",checkedAt=scan.NOW.isoformat(),count=0,message="No direct calendar"))
  added=matched=0
  for x in items:
   # Exclude canceled source entries when an official venue record has contrary status.
   prior=next((r for r in index[id] if not r.get("communitySource") and comparable(r,x)),None)
   if not prior:prior=next((r for r in cityidx[x["city"]] if not r.get("communitySource") and comparable(r,x)),None)
   if prior:
    matched+=1
    # Preserve official event identity and details. Add only reported showtimes within confirmed range.
    if not prior.get("performances") or (len(prior["performances"])<len(x["performances"]) and prior["date"]==x["date"] and prior["endDate"]==x["endDate"]):
     perf=[p for p in x["performances"] if prior["date"]<=p["date"]<=prior["endDate"]]
     if perf:prior["performances"]=perf;prior["performanceSource"]="Wisconsin Theater community calendar; confirm performance times with venue"
    continue
   rows.append(x);index[id].append(x);cityidx[x["city"]].append(x);added+=1
  s["communityCount"]=len(items);s["communityAdded"]=added;s["communityMatched"]=matched
  if s.get("status")!="checked":s["status"]="partial"
  if byid[id]["adapter"]=="witheater":s["message"]=f"Wisconsin Theater community calendar: {len(items)} productions; official calendar not independently verified"
  else:s["message"]=(s.get("message","")+"; Wisconsin Theater cross-check: "+str(matched)+" matches, "+str(added)+" additional reported productions").strip("; ")
  s["count"]=len(index[id])
  s["checkedAt"]=scan.NOW.isoformat()
 return scan.merge(rows)
